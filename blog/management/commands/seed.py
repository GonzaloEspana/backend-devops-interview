import random
import sys
import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from faker import Faker

from blog.models import Comment, Post, Tag, User

NUM_USERS = 1000
NUM_TAGS = 50
NUM_POSTS = 100_000
NUM_COMMENTS = 500_000
TAGS_PER_POST_AVG = 3
TITLE_POOL_SIZE = 10_000
BODY_POOL_SIZE = 10_000
BATCH = 1000


def print_progress_bar(current, total, task_name, elapsed_time=None):
    """Imprime una línea de progreso nueva por cada llamada (compatible con docker logs)."""
    filled = int(50 * current // total)
    percent = 100 * current // total
    bar = "█" * filled + "░" * (50 - filled)
    
    time_info = ""
    if elapsed_time is not None:
        time_info = f" | {int(elapsed_time)}s"

    sys.stderr.write(f"  {task_name}: {percent:3d}% |{bar}| {current:,}/{total:,}{time_info}\n")
    sys.stderr.flush()


class Command(BaseCommand):
    help = "Seed the database with users, tags, posts, and comments."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Seed even if data exists")

    def handle(self, *args, **opts):
        if User.objects.exists() and not opts["force"]:
            self.stdout.write("Database already has users; pass --force to seed anyway.")
            return

        if opts["force"]:
            self.stdout.write("🗑️  Limpiando datos existentes...")
            self.stdout.flush()
            Comment.objects.all().delete()
            Post.tags.through.objects.all().delete()
            Post.objects.all().delete()
            Tag.objects.all().delete()
            User.objects.all().delete()
            self.stdout.write(self.style.SUCCESS("✓ Datos anteriores eliminados\n"))
            self.stdout.flush()

        fake = Faker()
        Faker.seed(42)
        random.seed(42)

        now = timezone.now()
        three_years_ago = now - timedelta(days=365 * 3)

        total_start_time = time.time()

        # Seeding usuarios
        self.stdout.write("\n📝 Seeding usuarios...")
        self.stdout.flush()
        user_ids = self._seed_users(fake, now, three_years_ago)
        self.stdout.write(self.style.SUCCESS(f"✓ {User.objects.count():,} usuarios creados\n"))
        self.stdout.flush()

        # Seeding tags
        self.stdout.write("🏷️  Seeding tags...")
        self.stdout.flush()
        hot_tag_ids, cold_tag_ids = self._seed_tags(fake, now)
        self.stdout.write(self.style.SUCCESS(f"✓ {Tag.objects.count():,} tags creados\n"))
        self.stdout.flush()

        author_weights = _power_law_weights(len(user_ids), top_n=10, top_share=0.3)
        title_pool = [fake.sentence(nb_words=8).rstrip(".") for _ in range(TITLE_POOL_SIZE)]
        body_pool = [fake.text(max_nb_chars=600) for _ in range(BODY_POOL_SIZE)]

        # Seeding posts
        self.stdout.write(f"\n📝 Seeding {NUM_POSTS:,} posts...")
        self.stdout.flush()
        start_time = time.time()
        for current, total in self._seed_posts(user_ids, title_pool, body_pool, author_weights, three_years_ago, now):
            print_progress_bar(current, total, "Posts", time.time() - start_time)
        self.stdout.write(self.style.SUCCESS(f"✓ {Post.objects.count():,} posts creados\n"))
        self.stdout.flush()

        post_ids = list(Post.objects.values_list("id", flat=True))

        # Tags a posts
        self.stdout.write("🏷️  Vinculando tags a posts...")
        self.stdout.flush()
        start_time = time.time()
        for current, total in self._link_tags_to_posts(post_ids, hot_tag_ids, cold_tag_ids):
            print_progress_bar(current, total, "Tags", time.time() - start_time)
        self.stdout.write(self.style.SUCCESS(f"✓ Tags vinculados\n"))
        self.stdout.flush()

        # Seeding comentarios
        self.stdout.write(f"\n💬 Seeding {NUM_COMMENTS:,} comentarios...")
        self.stdout.flush()
        comment_pool = [fake.sentence(nb_words=random.randint(5, 30)) for _ in range(10_000)]
        start_time = time.time()
        for current, total in self._seed_comments(post_ids, user_ids, author_weights, comment_pool, three_years_ago, now):
            print_progress_bar(current, total, "Comentarios", time.time() - start_time)
        self.stdout.write(self.style.SUCCESS(f"✓ {Comment.objects.count():,} comentarios creados\n"))
        self.stdout.flush()

        total_elapsed = time.time() - total_start_time
        self.stdout.write(self.style.SUCCESS(f"\n🎉 ¡Seed completado exitosamente en {int(total_elapsed)} segundos!"))
        self.stdout.flush()

    def _seed_users(self, fake, now, three_years_ago):
        users = [
            User(
                username=f"user{i:05d}",
                email=f"user{i:05d}@example.com",
                display_name=fake.name(),
                bio=fake.text(max_nb_chars=200) if i % 4 == 0 else "",
                created_at=_random_time(three_years_ago, now),
            )
            for i in range(NUM_USERS)
        ]
        with transaction.atomic():
            User.objects.bulk_create(users, batch_size=BATCH)
        return [u.id for u in User.objects.all().only("id")]

    def _seed_tags(self, fake, now):
        hot_slugs = ["python", "django", "postgres", "devops", "sre"]
        tag_objs = [Tag(name=s.title(), slug=s, created_at=now) for s in hot_slugs]
        for _ in range(NUM_TAGS - len(hot_slugs)):
            word = fake.unique.word()
            tag_objs.append(Tag(name=word.title(), slug=slugify(word), created_at=now))
        with transaction.atomic():
            Tag.objects.bulk_create(tag_objs, batch_size=BATCH)
        tags = list(Tag.objects.all().only("id", "slug"))
        hot_tag_ids = [t.id for t in tags if t.slug in hot_slugs]
        cold_tag_ids = [t.id for t in tags if t.slug not in hot_slugs]
        return hot_tag_ids, cold_tag_ids

    def _seed_posts(self, user_ids, title_pool, body_pool, author_weights, three_years_ago, now):
        recent_days = 180
        recency_cutoff = now - timedelta(days=recent_days)
        total_batches = (NUM_POSTS // BATCH) + (1 if NUM_POSTS % BATCH else 0)
        created = 0

        for batch_num, chunk_start in enumerate(range(0, NUM_POSTS, BATCH)):
            chunk = []
            for i in range(chunk_start, min(chunk_start + BATCH, NUM_POSTS)):
                if random.random() < 0.5:
                    ts = _random_time(recency_cutoff, now)
                else:
                    ts = _random_time(three_years_ago, now)
                author_id = random.choices(user_ids, weights=author_weights, k=1)[0]
                chunk.append(
                    Post(
                        author_id=author_id,
                        title=random.choice(title_pool),
                        body=random.choice(body_pool),
                        is_published=random.random() < 0.9,
                        view_count=random.randint(0, 5000),
                        created_at=ts,
                    )
                )
            with transaction.atomic():
                Post.objects.bulk_create(chunk, batch_size=BATCH)
            created += len(chunk)

            if (batch_num + 1) % max(1, total_batches // 10) == 0 or (batch_num + 1) == total_batches:
                yield created, NUM_POSTS

    def _link_tags_to_posts(self, post_ids, hot_tag_ids, cold_tag_ids):
        through = Post.tags.through
        m2m_rows = []
        
        for post_num, pid in enumerate(post_ids):
            n_tags = max(1, int(random.gauss(TAGS_PER_POST_AVG, 1)))
            chosen = set()
            for _ in range(n_tags):
                if random.random() < 0.4 and hot_tag_ids:
                    chosen.add(random.choice(hot_tag_ids))
                else:
                    chosen.add(random.choice(cold_tag_ids))
            for tid in chosen:
                m2m_rows.append(through(post_id=pid, tag_id=tid))
            if len(m2m_rows) >= BATCH * 10:
                with transaction.atomic():
                    through.objects.bulk_create(m2m_rows, batch_size=BATCH, ignore_conflicts=True)
                m2m_rows = []
            
            if (post_num + 1) % max(1, len(post_ids) // 10) == 0:
                yield post_num + 1, len(post_ids)
        
        if m2m_rows:
            with transaction.atomic():
                through.objects.bulk_create(m2m_rows, batch_size=BATCH, ignore_conflicts=True)
        yield len(post_ids), len(post_ids)

    def _seed_comments(self, post_ids, user_ids, author_weights, comment_pool, three_years_ago, now):
        post_weights = _long_tail_weights(len(post_ids), top_pct=0.01, top_share=0.5)
        total_comment_batches = (NUM_COMMENTS // BATCH) + (1 if NUM_COMMENTS % BATCH else 0)
        delta_seconds = int((now - three_years_ago).total_seconds())
        created = 0

        for batch_num, chunk_start in enumerate(range(0, NUM_COMMENTS, BATCH)):
            batch_size = min(BATCH, NUM_COMMENTS - chunk_start)

            pids = random.choices(post_ids, weights=post_weights, k=batch_size)
            aids = random.choices(user_ids, weights=author_weights, k=batch_size)
            bodies = random.choices(comment_pool, k=batch_size)
            offsets = [random.randint(0, delta_seconds) for _ in range(batch_size)]

            chunk = [
                Comment(
                    post_id=pids[i],
                    author_id=aids[i],
                    body=bodies[i],
                    created_at=three_years_ago + timedelta(seconds=offsets[i]),
                )
                for i in range(batch_size)
            ]
            with transaction.atomic():
                Comment.objects.bulk_create(chunk, batch_size=BATCH)
            created += len(chunk)

            if (batch_num + 1) % max(1, total_comment_batches // 10) == 0 or (batch_num + 1) == total_comment_batches:
                yield created, NUM_COMMENTS


def _random_time(start, end):
    delta = end - start
    return start + timedelta(seconds=random.randint(0, int(delta.total_seconds())))


def _power_law_weights(n, top_n, top_share):
    weights = [1.0] * n
    bonus = (top_share * n) / max(top_n, 1)
    for i in range(min(top_n, n)):
        weights[i] = 1.0 + bonus
    return weights


def _long_tail_weights(n, top_pct, top_share):
    weights = [1.0] * n
    top_n = max(1, int(n * top_pct))
    bonus = (top_share * n) / top_n
    for i in range(top_n):
        weights[i] = 1.0 + bonus
    return weights

