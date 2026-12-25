<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.svg">
  <img src="docs/img/logo-light.svg" alt="Orbit" width="400">
</picture>

**Todos tus proyectos en una sola pantalla de la terminal: iniciarlos, probarlos, guardarlos y publicarlos, sean del lenguaje que sean.**

<a href="https://github.com/wolkowyski/orbit-term/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/wolkowyski/orbit-term/tests.yml?branch=main&style=flat-square&labelColor=171A24&color=9ECE6A&label=tests" alt="tests"></a>
<a href="https://github.com/wolkowyski/orbit-term/releases/latest"><img src="https://img.shields.io/github/v/release/wolkowyski/orbit-term?style=flat-square&labelColor=171A24&color=7DCFFF&label=versi%C3%B3n" alt="versión"></a>
<img src="https://img.shields.io/badge/Python-3.11%2B-E0AF68?style=flat-square&labelColor=171A24&logo=python&logoColor=white" alt="Python: 3.11+">
<img src="https://img.shields.io/badge/dependencias-ninguna-9ECE6A?style=flat-square&labelColor=171A24" alt="dependencias: ninguna">
<img src="https://img.shields.io/badge/funciona%20en-Windows%20%C2%B7%20Linux%20%C2%B7%20macOS-7AA2F7?style=flat-square&labelColor=171A24" alt="funciona en: Windows · Linux · macOS">
<a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-8B93A7?style=flat-square&labelColor=171A24" alt="licencia: MIT"></a>

[English](README.md) | **Español**

[Cómo funciona](#ya-conoce-tu-proyecto) &nbsp;|&nbsp; [Tests](#los-tests-uno-por-uno-mientras-corren) &nbsp;|&nbsp; [Git](#git-con-vuelta-atrás) &nbsp;|&nbsp; [Instalación](#instalación) &nbsp;|&nbsp; [Línea de comandos](#sin-abrirlo) &nbsp;|&nbsp; [Temas](#diez-temas)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/img/es/tour-still.webp">
  <img src="docs/img/es/tour.webp" alt="Orbit abre con su lista de proyectos. Uno se encuentra escribiendo, su tablero muestra cambios, tests y actividad, y después vienen los cambios sin guardar y el historial" width="100%">
</picture>

<sub>El programa real con proyectos inventados. No está acelerado. Puedes abrir los mismos con <code>python tools/demo.py --lang es</code>.</sub>

</div>

| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/any-dark.svg"><img src="docs/img/icons/any-light.svg" alt="" width="36"></picture><br>Cualquier lenguaje | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/calm-dark.svg"><img src="docs/img/icons/calm-light.svg" alt="" width="36"></picture><br>No se pierde nada | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/light-dark.svg"><img src="docs/img/icons/light-light.svg" alt="" width="36"></picture><br>Liviano |
|---|---|---|
| Lee los archivos que tu proyecto ya tiene, como `package.json` o `Cargo.toml`, y sabe cómo iniciarlo, probarlo y compilarlo. No hay nada que configurar. | Los archivos, commits y ramas que deshaces o borras quedan 14 días en una papelera. Las acciones peligrosas piden escribir una palabra antes. | Solo Python, sin ningún otro paquete. Abre en 93 ms y lee tus proyectos de fondo. |

Cada proyecto se inicia a su manera. Después de un mes sin tocar uno, cuesta acordarse de si era `npm run dev`, `cargo run` o un script, y de qué había quedado a medias. Orbit los pone a todos en una pantalla con su estado, y le da a cada uno el mismo menú.

## Ya conoce tu proyecto

<img src="docs/img/es/how.svg" alt="package.json, pyproject.toml, Cargo.toml, go.mod, pom.xml y compose.yaml entran en Orbit y salen como las mismas cinco tareas: iniciar, tests, compilar, revisar e instalar" width="100%">

Un repositorio con un `backend` y un `frontend` recibe las tareas de los dos. Si Orbit se equivoca, eliges el comando en Ajustes o agregas el tuyo. En Python usa solo el entorno virtual del proyecto.

<details>
<summary>Las 19 tecnologías que reconoce</summary>

| Tecnología | Qué busca |
|---|---|
| Python | `pyproject.toml`, `requirements.txt`, `main.py`, `manage.py`, pytest o unittest, uv, Poetry, poe, pdm |
| Node.js | los scripts de `package.json`, con npm, pnpm, Yarn o Bun, el que use el proyecto |
| Rust, Go, Zig, Swift | `Cargo.toml`, `go.mod` (y cada `cmd/`), `build.zig`, `Package.swift` |
| Java y Kotlin | `pom.xml`, `build.gradle`, Spring Boot, y el `mvnw` o `gradlew` del proyecto |
| .NET, PHP, Ruby, Elixir, Dart | `*.csproj`, `composer.json`, Laravel, `Gemfile`, Rails, `mix.exs`, Phoenix, `pubspec.yaml`, Flutter |
| Deno, C y C++ | las tareas de `deno.json`, `CMakeLists.txt` |
| Make, just, Docker Compose | los objetivos del `Makefile`, las recetas del `justfile`, `compose.yaml` |
| Una página | `index.html`: la sirve y abre el navegador |

Sin ninguno de esos archivos, dice en qué lenguaje está la mayor parte del código, y el resto del menú funciona igual.

</details>

## Los tests, uno por uno, mientras corren

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/img/es/tests-still.webp">
  <img src="docs/img/es/tests.webp" alt="141 tests de cinco archivos llenan filas de puntos mientras corren. Uno se pone rojo, y debajo de la lista aparecen su nombre, el motivo y la línea" width="100%">
</picture>

<sub>141 tests reales en unos cuatro segundos, con un fallo a propósito.</sub>

Cada archivo es una fila y cada test un punto. Cuando uno falla ves por qué y en qué línea, y puedes abrirlo en tu editor o repetir solo ese. Funciona con unittest, pytest, `cargo test`, `go test`, Jest, Vitest, Mocha y `node --test`. Con cualquier otra herramienta ves su salida tal como llega.

## Git, con vuelta atrás

<img src="docs/img/es/states.svg" alt="Lo que está sin guardar se puede apartar, guardar en un commit o deshacer. Lo deshecho o borrado queda 14 días en la papelera de Orbit, y de ahí vuelve. Los commits se suben a GitHub y se traen" width="100%">

El menú de Git dice lo que va a hacer con palabras simples, y antes de hacerlo muestra los commits o archivos que toca.

| | |
|---|---|
| <img src="docs/img/es/changes.webp" alt="Dos archivos cambiados y marcados, con el diff del primero al lado" width="100%"><br>**Elegir qué va en el commit.** Marcas archivos, ves qué cambió en cada uno, y guardas o deshaces solo esos. | <img src="docs/img/es/history.webp" alt="El historial con una rama dibujada como rieles, una línea de tiempo arriba y el detalle de un commit" width="100%"><br>**El historial, dibujado.** Las ramas como rieles, las versiones y lo que falta subir. Desde acá vuelves a cualquier commit. |

En el menú hay más: fusionar resolviendo los conflictos archivo por archivo, renombrar commits viejos, recuperar los borrados, apartar cambios para después, y buscar commits por mensaje, código o persona. Con [GitHub CLI](https://cli.github.com) instalado, también lista los pull requests, los issues y los chequeos de los últimos commits.

**Publicar una versión** lleva tres teclas. Orbit propone el número según lo que cambió, lo escribe en el archivo donde tu proyecto lo guarda, suma las notas a `CHANGELOG.md` si existe, y hace el commit y la etiqueta.

## Lo demás de un proyecto

<img src="docs/img/es/home.webp" alt="La lista de proyectos con la tecnología, la rama, los cambios sin guardar, los commits por subir, el último commit y la actividad de cada uno" width="100%">

La primera pantalla responde qué dejaste a medias: cambios sin guardar, commits que no subiste, tests que fallaron. Escribe parte de un nombre o de un lenguaje para filtrar, y `Ctrl+K` encuentra cualquier proyecto, acción o ajuste.

| | |
|---|---|
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/files-dark.svg"><img src="docs/img/icons/files-light.svg" alt="" width="28"></picture> **Archivos** | Recorrerlos con una vista previa, o encontrar cualquiera con unas letras de su ruta. Buscar un texto o listar los TODO, y abrir el editor en esa línea. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/packages-dark.svg"><img src="docs/img/icons/packages-light.svg" alt="" width="28"></picture> **Paquetes** | Ver cuáles tienen una versión nueva, marcarlos y actualizarlos. Con npm, pip, Cargo, Go, Composer, Bundler y otros. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/commands-dark.svg"><img src="docs/img/icons/commands-light.svg" alt="" width="28"></picture> **Comandos** | Todo lo que tu proyecto puede correr, más los comandos que agregues. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/clean-dark.svg"><img src="docs/img/icons/clean-light.svg" alt="" width="28"></picture> **Liberar espacio** | Encuentra cachés, compilaciones y `node_modules` con su tamaño. Solo lo que tus herramientas pueden volver a hacer, nunca un archivo que Git guarda. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/activity-dark.svg"><img src="docs/img/icons/activity-light.svg" alt="" width="28"></picture> **Tu actividad** | Un año de tus commits en todos tus proyectos, día por día. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/notes-dark.svg"><img src="docs/img/icons/notes-light.svg" alt="" width="28"></picture> **Pendientes** | Una lista corta por proyecto, guardada fuera del repositorio. |

| | |
|---|---|
| <img src="docs/img/es/activity.webp" alt="Un mapa de un año de commits, y debajo los commits del día marcado en cada proyecto" width="100%"><br>**Tu actividad.** Lo que hiciste cada día, en todos tus proyectos. | <img src="docs/img/es/files.webp" alt="El explorador de archivos con uno encontrado escribiendo, y su código al lado" width="100%"><br>**Los archivos.** Unas letras alcanzan para encontrar uno. |
| <img src="docs/img/es/project.webp" alt="El tablero de un proyecto: cambios, tests, último commit, GitHub y un mapa de doce semanas, con el menú debajo" width="100%"><br>**Un proyecto.** Su estado arriba, y el mismo menú para todos. | <img src="docs/img/es/release.webp" alt="La ventana que publica la versión 1.5.0, con lo nuevo y lo arreglado" width="100%"><br>**Una versión nueva.** Las notas salen de tus commits. |

## Instalación

Necesitas Python 3.11 o más nuevo. Git es opcional: sin él funciona todo menos su menú.

```bash
pipx install git+https://github.com/wolkowyski/orbit-term
orbit
```

Con [uv](https://docs.astral.sh/uv/), `uv tool install git+https://github.com/wolkowyski/orbit-term`. Sin instalar nada:

```bash
git clone https://github.com/wolkowyski/orbit-term.git
cd orbit-term
python main.py
```

La primera vez elige **Buscar en una carpeta** y Orbit agrega todos los proyectos que encuentre adentro. Habla español e inglés, por defecto en el idioma de tu computadora.

Se usa con el ratón o con el teclado:

| Tecla | Qué hace |
|---|---|
| Flechas y `Enter`, o un número y `Enter` | elegir |
| Cualquier palabra | filtrar la lista |
| `Ctrl+K` | encontrar cualquier acción, ajuste o proyecto |
| `Ctrl+F` en la lista | marcar un favorito |
| `Shift` y las flechas | recorrer lo que está al lado de una lista |
| `Esc` | borrar lo escrito, o volver |
| `F1` | todas las teclas |

## Sin abrirlo

```bash
orbit                    # la lista de proyectos
orbit solar              # abre el proyecto que empieza así
orbit solar --run        # lo inicia acá, sin abrir Orbit
orbit solar --run lint   # una de sus tareas
orbit --test             # los tests del proyecto de esta carpeta
orbit --list             # todos los proyectos con su estado
orbit --add              # agrega esta carpeta
```

`--run` y `--test` terminan con el código del programa, así que sirven dentro de un script.

## Diez temas

<img src="docs/img/themes.webp" alt="El tablero de un proyecto en seis temas: Nocturno, Claro, Brasa, Bosque, Sakura y Ámbar" width="100%">

Se eligen en Ajustes, y la pantalla cambia mientras recorres la lista. Todos tienen un contraste de 4,5 o más, y se respeta `NO_COLOR`. Un tema es un archivo de colores en `orbit/themes/`.

## Más rápido que la versión 1

<img src="docs/img/es/speed.svg" alt="Milisegundos antes y después: abrir Orbit 148 y 93, listar 60 ramas 3132 y 47, abrir el historial 572 y 88, buscar commits borrados 4193 y 38, abrir un proyecto 228 y 125" width="100%">

<details>
<summary>Cómo se midió</summary>

La misma computadora (Ryzen 5 7600, Windows 11, Python 3.14) y el mismo trabajo en las dos versiones, alternadas, con la mediana de todas las corridas. «Abrir Orbit» va desde el proceso hasta la primera lista dibujada, y 20 de esos milisegundos son de Python. Los otros cuatro usan un repositorio inventado con 51.000 commits, 60 ramas y 165 entradas en su reflog.

La versión 1 le preguntaba a Git una vez por rama y una vez por commit; la 2 pregunta una sola vez. Además dibujaba la pantalla entera con cada tecla, y ahora escribe solo los renglones que cambiaron.

</details>

## Para qué no sirve

Orbit no reemplaza a tu editor ni es un cliente de Git completo: para un rebase complejo o un commit línea por línea, usa Git directamente o algo como [lazygit](https://github.com/jesseduffield/lazygit). Tampoco despliega nada. Y solo ve los proyectos de esta computadora.

## Cómo está hecho

Solo la biblioteca estándar: ningún framework dibuja las pantallas. [docs/architecture.md](docs/architecture.md) explica las partes, con diagramas, y dónde tocar para sumar una tecnología, una acción, un idioma o un tema (en inglés).

```bash
python tests/run.py          # todos los tests, varios archivos a la vez
python tests/run.py sync     # un archivo
python tools/demo.py         # Orbit con proyectos inventados
```

Son más de 340 tests. Aprietan teclas y hacen clic en una terminal simulada, y usan repositorios temporales: nunca tocan los tuyos. Corren en Windows, Linux y macOS con cada cambio.

Tu lista de proyectos y tus ajustes están en la carpeta de configuración de tu usuario (`%APPDATA%\Orbit` en Windows, `~/.config/Orbit` en Linux y macOS), nunca dentro de un proyecto. Orbit no manda nada a ningún lado: las únicas conexiones son las que hacen Git, `gh` o tu gestor de paquetes cuando se lo pides.

## De dónde viene

Orbit empezó como **Pykito Menu**, un menú de terminal para proyectos de Python de [disruptedtag](https://github.com/disruptedtag). Lo que se configuró con ese nombre sigue funcionando.

[MIT](LICENSE) © Braian Leonel Wolkowyski
