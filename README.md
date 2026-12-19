# Pykito Menu

Menú de terminal para manejar proyectos de Python/PySide: iniciar el programa y sus tests, entornos virtuales,
Git (commits, versiones, ramas, historial) y releases. Funciona con el ratón en Windows, Linux y macOS.

## Abrir el menú

Desde esta carpeta:

```
python main.py
```

Con el teclado: flechas y Enter, o el número de la opción. Escribiendo una palabra se filtra la lista,
Ctrl+K busca cualquier acción del proyecto y F1 muestra todas las teclas.

## Correr los tests

```
python tools/tests/run_tests.py                 todos
python tools/tests/run_tests.py --list          ver los grupos
python tools/tests/run_tests.py --group git     un grupo
python tools/tests/run_tests.py --failed        repetir los que fallaron la última vez
```

También desde el menú: en la lista de proyectos, **Herramientas**. Los tests nunca tocan tu terminal, tus
proyectos ni tus repositorios reales (usan carpetas temporales) y solo necesitan Python, sin instalar nada.

## Estructura

```
main.py              abre el menú
menu/
  app.py             lista de proyectos, menú de cada proyecto y búsqueda general (Ctrl+K)
  actions.py         todas las acciones con nombre: de acá salen los menús, la búsqueda y los recientes
  ui/                piezas de pantalla reutilizables: cuadros de texto, botones, scroll, selección,
                     preguntas, búsqueda y la sesión que dibuja todo
  term/              teclado y ratón de cada sistema (Windows, Linux/macOS)
  core/              proyectos.json, recientes y validaciones
  git/               menú de Git
  project/           ajustes, asistente de proyecto nuevo, entornos virtuales y ejecución
  tools/             Herramientas: correr los tests y mostrar sus resultados
  lang/es/           todos los textos de pantalla
tools/tests/         tests y el programa que los corre
```

## Idiomas

Todos los textos están en `menu/lang/es/`. Para agregar un idioma se copia esa carpeta con otro nombre
(por ejemplo `menu/lang/en/`), se traducen los textos y se abre con la variable `PYKITO_LANG=en`. Lo que falte
traducir sale en español. No hace falta tocar el código.

## Variables útiles

- `PYKITO_LANG`: idioma de los textos (por defecto `es`).
- `PYKITO_PLAIN=1`: menú en texto simple, sin pantalla completa ni ratón.
- `PYKITO_MENU_CONFIG`: usar otro archivo `proyectos.json`.
