#!/usr/bin/env bash
set -e

# Colores para la consola
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

print_header() {
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ $1${NC}"
}

# Ejecuta migraciones
print_info "Aplicando migraciones..."
uv run python manage.py migrate --no-input 2>&1 | grep -E "(Running migrations|OK|Applying)" || true

# Verifica si la BD está vacía
USER_COUNT=$(uv run python manage.py shell -c "
from blog.models import User
print(User.objects.count())
" 2>/dev/null | grep -oP '[0-9]+$' | head -1)

if [ -z "$USER_COUNT" ] || [ "$USER_COUNT" -eq 0 ]; then
    print_header "🚀 INICIALIZANDO BASE DE DATOS"
    
    echo -e "\n${CYAN}📊 Seed Plan:${NC}"
    echo -e "  • ${YELLOW}1,000${NC} usuarios"
    echo -e "  • ${YELLOW}50${NC} tags"
    echo -e "  • ${YELLOW}100,000${NC} posts"
    echo -e "  • ${YELLOW}500,000${NC} comentarios"

    uv run python manage.py seed
    
    print_header "✨ INICIALIZACIÓN COMPLETADA"
    echo -e "${GREEN}Tu aplicación está lista para usar${NC}\n"
    echo -e "${BLUE}📍 URL:${NC} ${GREEN}http://localhost:8000${NC}"
    echo -e "${BLUE}🗄️  BD:${NC} ${GREEN}postgres://postgres@db:5432/backend_devops_interview${NC}\n"
else
    print_header "⚡ MODO DESARROLLO"
    echo -e "${GREEN}Base de datos ya inicializada${NC}"
    echo -e "${CYAN}Usuarios:${NC} ${GREEN}$USER_COUNT${NC}\n"
fi

echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
exec uv run python manage.py runserver 0.0.0.0:8000
