<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-oscuro.svg">
    <img src="docs/img/logo-claro.svg" alt="Orbit" width="380">
  </picture>
</p>

<p align="center"><b>Tus proyectos de Python, a un toque.</b><br>
Un menú de terminal para abrir tus programas, correr sus tests, manejar Git, entornos virtuales y versiones,
todo con el ratón o el teclado.</p>

<p align="center">
  <a href="https://github.com/wolkowyski/orbit-term/actions/workflows/tests.yml"><img src="https://github.com/wolkowyski/orbit-term/actions/workflows/tests.yml/badge.svg" alt="Pruebas"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB" alt="Python 3.10 o más nuevo">
  <img src="https://img.shields.io/badge/dependencias-ninguna-9ECE6A" alt="Sin dependencias">
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20Linux%20%C2%B7%20macOS-7DCFFF" alt="Windows, Linux y macOS">
  <img src="https://img.shields.io/badge/idiomas-espa%C3%B1ol%20%C2%B7%20English-E0AF68" alt="Español e inglés">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-8B93A7" alt="Licencia MIT"></a>
</p>

<p align="center"><img src="docs/img/demo.gif" alt="Orbit abriendo, entrando a un proyecto con su panel, al menú de Git, al historial y buscando una acción" width="860"></p>

## Qué es

Orbit junta en una sola pantalla lo que hacés todos los días con un proyecto de Python o PySide. Elegís el
proyecto y tenés a mano iniciarlo, correr sus tests, hacer un commit, crear una rama, volver a una versión
anterior o armar el zip de una release, sin acordarte de ningún comando.

Está pensado para quien no quiere pelearse con la terminal: todo se explica con palabras simples, las acciones
peligrosas piden confirmación y nada se borra sin avisar.

## Lo que trae

- **Panel del proyecto:** al entrar ves la rama, la versión del último tag, los cambios sin guardar, el último
  commit, si estás al día con GitHub, cómo vienen los tests y un mapa de actividad de las últimas 12 semanas.
- **Git sin comandos:** commits, tags, zips, volver atrás sin perder nada, renombrar commits viejos, recuperar lo
  borrado, ramas y fusiones con conflictos resueltos paso a paso.
- **Historial gráfico:** las ramas dibujadas como rieles, con una cinta de tiempo arriba que marca los tags y el
  commit elegido. Elegís uno y ves sus archivos, sus cambios o volvés a él.
- **Conectado a GitHub:** subir y traer con un toque, conectar o cambiar el repositorio, y empezar un proyecto
  nuevo trayéndolo de GitHub. Si los dos lados cambiaron, Orbit te deja traer primero o subir forzando.
- **Papelera:** lo que descartás o borrás queda 14 días en la papelera y se puede recuperar, archivos y commits.
- **Tests en vivo:** cada grupo de tests se llena de puntos verdes, rojos o grises mientras corre. Si algo
  falla, lo abrís en el editor en la línea justa o repetís solo ese test.
- **Buscar en todo:** `Ctrl+K` encuentra cualquier acción del proyecto, y lo usado hace poco aparece primero.
- **Ratón de verdad:** clic, rueda, selección arrastrando y doble clic para copiar, en Windows y en Linux/macOS.
- **Entornos virtuales:** crea el venv con la versión de Python y de PySide que necesites.
- **Temas de color:** se eligen en Ajustes y la pantalla los muestra mientras pasás por cada uno.
- **Transiciones:** los menús entran deslizando hacia el lado al que vas. Se apagan en Ajustes.
- **Español e inglés:** se cambia en Ajustes; sumar otro idioma es copiar una carpeta y traducir.
- **Sin instalar nada:** solo usa lo que ya trae Python.

## Capturas

| Tus proyectos | Un proyecto con su panel |
| --- | --- |
| <img src="docs/img/lista.png" alt="Lista de proyectos"> | <img src="docs/img/proyecto.png" alt="Menú de un proyecto con su panel y el mapa de actividad"> |
| **Historial gráfico** | **Tests en vivo** |
| <img src="docs/img/historial.png" alt="Historial con las ramas como rieles y la cinta de tiempo"> | <img src="docs/img/tests-en-vivo.png" alt="Tests corriendo con puntos por grupo"> |
| **Menú de Git** | **Ajustes de Orbit** |
| <img src="docs/img/git.png" alt="Menú de Git"> | <img src="docs/img/ajustes.png" alt="Ajustes de Orbit"> |

<p align="center"><img src="docs/img/temas.png" alt="El menú de un proyecto en cuatro temas de color" width="860"></p>

## Empezar

Necesitás Python 3.10 o más nuevo. Git es opcional: sin Git funciona todo menos su menú.

```
git clone https://github.com/wolkowyski/orbit-term.git
cd orbit-term
python main.py
```

La primera vez te pide el nombre y la carpeta de tu primer proyecto. Después todo se elige desde el menú.

## Teclas

| Tecla | Qué hace |
| --- | --- |
| Flechas y Enter | moverse y elegir |
| Un número y Enter | elegir esa opción directo |
| Escribir una palabra | filtra la lista |
| `Ctrl+K` | buscar cualquier acción del proyecto |
| Esc | borrar lo escrito o volver |
| `F1` o `?` | ver todas las teclas |
| Ratón | clic para elegir, rueda para subir y bajar, arrastrar para seleccionar |

## Pruebas

Orbit tiene más de 260 pruebas automáticas. Simulan teclas, clics y pantallas, así que son rápidas y nunca tocan
tu terminal, tus archivos ni tus repositorios. Las de GitHub usan un servidor de prueba en una carpeta temporal.

```
python tools/tests/run_tests.py                 todas
python tools/tests/run_tests.py --list          ver los grupos
python tools/tests/run_tests.py --group git     un grupo
python tools/tests/run_tests.py --failed        repetir las que fallaron
python tools/tests/run_tests.py --events        avisar cada prueba mientras corre
```

También se corren desde el propio menú, en **Herramientas**, y solas en GitHub cada vez que se sube algo, en
Windows, Linux y macOS.

## Cómo está armado

```
main.py              abre Orbit
menu/
  app.py             lista de proyectos, menú de cada proyecto y búsqueda general
  app_settings.py    ajustes de Orbit: tema, idioma y animación
  actions.py         todas las acciones con nombre: de acá salen menús, búsqueda y recientes
  ui/                piezas de pantalla: menús, preguntas, visor, panel e inicio
  term/              teclado y ratón de Windows y de Linux/macOS
  core/              proyectos.json, ajustes.json, recientes, papelera y validaciones
  git/               menú de Git, historial gráfico, GitHub y papelera
  project/           ajustes del proyecto, asistente, entornos, ejecución y panel
  tools/             Herramientas: correr las pruebas en vivo y mostrar sus resultados
  lang/es · lang/en  todos los textos de pantalla
  themes/            las paletas de color
  assets/            el logo
tools/
  tests/             las pruebas y el programa que las corre
  capture/           genera las capturas de este README
```

En [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) hay diagramas de cómo se conectan las partes, cómo viaja una
tecla hasta una acción y cómo funcionan las pruebas.

## Personalizar

- **Un tema nuevo:** un archivo en `menu/themes/` con sus colores (códigos de terminal o `#rrggbb`) y su nombre
  en `menu/lang/*/themes.json`.
- **Un idioma nuevo:** copiar `menu/lang/es` con otro nombre y traducir los textos. Lo que falte sale en español.
- **Variables de entorno:** `ORBIT_LANG` (idioma), `ORBIT_PLAIN=1` (texto simple, sin pantalla completa),
  `ORBIT_MENU_CONFIG` (usar otro `proyectos.json`), `ORBIT_NO_TRANSITIONS=1` (sin deslizar entre menús).

Tus proyectos se guardan en `proyectos.json`, en la carpeta de configuración de tu usuario (en Windows,
`%APPDATA%\Orbit`), nunca dentro de los proyectos.

## De dónde viene

Orbit empezó como **Pykito Menu**, el menú de terminal de [disruptedtag](https://github.com/disruptedtag).
Lo que se configuró con ese nombre sigue funcionando: los datos se copian solos a la carpeta nueva y las
variables `PYKITO_` siguen andando.

## Licencia

Orbit se comparte con la [licencia MIT](LICENSE): podés usarlo, cambiarlo y compartirlo, siempre que se mantenga el aviso
de quiénes lo hicieron.
