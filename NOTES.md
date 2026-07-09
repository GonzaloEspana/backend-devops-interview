Hola! Tal como pide la tarea voy a explicar en cada uno de los tres puntos como abordé la tarea

## Cómo correr el proyecto

Requisito: Docker con Docker Compose v2.

Para levantar el entorno de desarrollo desde cero:

```sh
docker compose up --build
```

Ese comando construye la imagen, levanta Postgres, espera a que la base esté disponible, aplica migraciones y ejecuta el
seed automáticamente si la base está vacía. Luego deja la API disponible en:

- API docs: http://localhost:8000/api/docs

También dejé `setup.sh` como opcional para el mismo flujo:

```sh
./setup.sh
```

Para reiniciar desde una base limpia:

```sh
docker compose down -v
docker compose up --build
```

## 1. Developer experience

Este tema lo abordé desde un punto de vista personal porque creo que
los desarrolladores deberían pasar el menor tiempo posible configurando
entornos, consiguiendo datos de prueba e ir directo al grano, programar,
hacer desarrollos que generen valor.

Cambios efectuados:

- Docker para desarrollo
    - Probé esto en un mac en blanco, dio la casualidad
      tuve que instalar postgres, uv, python ¿me falta algo? ya con tres cosas
      y con las configuraciones respectivas creo que vale la pena mejorarlo, no se
      puede peder ese tiempo en preparar el entorno.
- Mejora de la información entregada por terminal
    - Al momento de ejecutarlo por primera vez demoraba bastante en
      poblarse la base de datos, alguien más podría pensar que
      se quedó pegado o no estaba funcionando, para mejorar esto
      agregue logs en la terminal para ayudar a los desarrolladores
- Disminución del tiempo de poblar la data
    - Al momento de poblar la base de datos se demoraba bastante, más de
      una hora en la primera vez que hice la prueba. Para mejorarlo refactoricé el script de carga usando `bulk_create`
      nativo de Django. Antes se guardaba registro por registro, lo que hacía un llamado a la base de datos por cada
      iteración. Al pasar los inserts a bloque, el tiempo de carga bajó de una hora a solo unos segundos, lo que hace el
      setup inicial mucho más fluido.

## 2. Performance

- Paginación
    - Agregué paginación a los endpoints que listaban contenido (`/posts`, `/posts/search` y `/posts/by-tag`). Me
      di cuenta de que la API estaba devolviendo todos los registros de la
      base de datos de golpe. Esto a futuro iba a colapsar la memoria del servidor y generar tiempos de respuesta
      larguísimos.
- Consultas N+1 y falta de optimización de las consultas
    - Revisando la API noté el clásico problema de N+1 queries. Al listar los posts, se hacía una consulta adicional
      por cada autor y por cada grupo de tags. Lo solucioné usando `.select_related()` para traer los datos del autor
      (Foreign Key) y `.prefetch_related()` para los tags (Many-to-Many). Además, aproveché de agregar `.defer("body")`
      en
      los listados para no cargar en memoria el texto largo del post si no se va a usar, aliviando mucho el consumo de
      RAM.

## 3. Production readiness.

- Docker productivo
    - ¿Por qué?: El `docker-compose.yml` base levantaba el entorno con `runserver` y montaba volúmenes locales, lo que
      es inseguro y poco óptimo en un ambiente real. Armé un `Dockerfile.prod` usando *multi-stage builds* para
      descartar todo el caché y herramientas de desarrollo, dejando una imagen final súper liviana y segura. Además,
      esto lo dejé corriendo con un servidor WSGI (como Gunicorn/Uvicorn) preparado para manejar concurrencia de verdad.
    - Variable de entorno harcodeadas: para temas de hacer más rápidas las pruebas se dejaron harcodeadas las variables
      de entorno, sé que no es una buena práctica y están así simplemente para hacer más rápidas las pruebas de esta
      evaluación.

## Que no se hizo deliberadamente

- **Refactorización de Búsqueda Compleja (Full-Text Search)**: Aunque el endpoint de búsqueda usa `icontains` (lo cual
  genera un escaneo completo en BD), preferí no meter migraciones complejas ni índices GIN en Postgres en esta
  iteración. Resolví primero el problema crítico de la sobrecarga de memoria (paginación) y los queries N+1, lo cual ya
  genera un impacto gigante.
- **Flujos de trabajo avanzados con IA**: Por cuestiones de ahorro de tokens, no utilicé Spec Driven Developments,
  agentes en paralelo u otras técnicas. Si bien utilicé una que otra skill fue todo bajo demanda, y no ejecuté comando
  por medio de la IA por cuestiones de ahorro.
- **Agregar un Proxy Inverso (Nginx)**: Si bien armé un `Dockerfile.prod` listo con Gunicorn, omití levantar un
  contenedor de Nginx en la orquestación. El objetivo era demostrar que la app de Django ya está optimizada y lista para
  producción (WSGI/Multi-stage) sin sobrecomplicar el setup para quien revise la prueba.

## Que haría

- **Implementar Full-Text Search Nativo**: Aprovechando que ya usamos Postgres, crearía un campo `SearchVectorField` en
  la tabla de posts con un índice GIN. Esto haría que la búsqueda de texto (`/posts/search?q=`) pase de milisegundos a
  microsegundos, incluso con millones de registros.
- **Capa de Caché con Redis**: Agregaría Redis para cachear operaciones costosas de lectura. Por ejemplo, los endpoints
  de detalle de usuario hacen `.count()` en vivo para posts y comentarios, lo que podría guardarse en caché para no
  golpear la base de datos innecesariamente.
- **Pipeline de CI/CD Completo**: Armaría un workflow de GitHub Actions que ejecute automáticamente los tests, pase los
  linters (`ruff`) y construya la imagen productiva (`Dockerfile.prod`) que dejé lista.
- **Heathcheck**: Netamente para confirmar que la app está funcionando correctamente en producción

## Nota sobre uso de IA

Usé IA como apoyo de escritura de código, investigación y revisión. Las decisiones principales ya las tenía claras:
quería usar Docker para simplificar el setup, agregar paginación, optimizar queries obvias y mejorar la experiencia del
seed.

Mi flujo normal es escribir lo que quiero y pedirle a la IA que mejoré mi prompt, para posteriormente en un contexto en
limpio iniciar la tarea.

Dado de que las herramientas de IA son caras, estuve iterando con distintas IAs y perdí la mayoría de las conversaciones
a continuación dejo un ejemplo de los prompts similares que ejecuté para hacer este proyecto.

Prompts representativos:

- "Quiero que con `docker compose up --build` el proyecto quede andando solo: Postgres, migraciones, seed si la base
  está vacía y luego runserver."
- "Revisa este `api.py` como reviewer. Me interesa encontrar N+1 queries y cosas obvias que hagan lentos los listados."
- "Con 100k posts y 500k comentarios, devolver todo sin paginar va a ser un problema. Ayúdame a implementar paginación
  simple con limit/offset."
- "El seed se demora mucho y no queda claro si avanza. Quiero usar `bulk_create` por lotes y logs de progreso para
  Docker."