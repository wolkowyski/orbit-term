<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.svg"><img src="docs/img/logo-light.svg" alt="Orbit" width="360"></picture>

# Orbit: todos tus proyectos en una terminal

**Inicia, prueba, guarda y publica cualquier proyecto, sea del lenguaje que sea.**

Orbit lee los archivos que cada proyecto ya tiene y les da a todos el mismo menú.<br>Funciona en la terminal, con el mouse o el teclado, en Windows, Linux y macOS.

<a href="https://github.com/wolkowyski/orbit-term/releases/latest/download/orbit-windows-x64.zip"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/es/download-windows-dark.svg"><img src="docs/img/es/download-windows-light.svg" alt="Descargar para Windows" height="46"></picture></a>
<a href="https://github.com/wolkowyski/orbit-term/releases/latest/download/orbit-linux-x64.tar.gz"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/es/download-linux-dark.svg"><img src="docs/img/es/download-linux-light.svg" alt="Descargar para Linux" height="46"></picture></a>

<a href="https://github.com/wolkowyski/orbit-term/releases/latest"><img src="https://img.shields.io/github/v/release/wolkowyski/orbit-term?style=flat-square&color=2f81f7&label=versi%C3%B3n" alt="versión"></a>
<a href="https://github.com/wolkowyski/orbit-term/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/wolkowyski/orbit-term/tests.yml?branch=main&style=flat-square&label=tests" alt="tests"></a>
<img src="https://img.shields.io/badge/dependencias-ninguna-3fb950?style=flat-square" alt="dependencias: ninguna">
<a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-6e7681?style=flat-square" alt="licencia: MIT"></a>

<img src="https://img.shields.io/badge/Python%203.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
<img src="https://img.shields.io/badge/Git-F05032?style=flat-square&logo=git&logoColor=white" alt="Git">
<img src="https://img.shields.io/badge/GitHub%20CLI-444444?style=flat-square&logo=github&logoColor=white" alt="GitHub CLI">
<img src="https://img.shields.io/badge/Windows-0078D4?style=flat-square" alt="Windows">
<img src="https://img.shields.io/badge/Linux-444444?style=flat-square&logo=linux&logoColor=white" alt="Linux">
<img src="https://img.shields.io/badge/macOS-444444?style=flat-square&logo=apple&logoColor=white" alt="macOS">
<img src="https://img.shields.io/badge/Ruff-444444?style=flat-square&logo=ruff&logoColor=white" alt="Ruff">
<img src="https://img.shields.io/badge/PyInstaller-4B6A88?style=flat-square" alt="PyInstaller">
<img src="https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="GitHub Actions">

[English](README.md) · **Español**

[El problema](#-el-problema) &nbsp;·&nbsp;
[Qué hace](#-qué-hace) &nbsp;·&nbsp;
[Instalación](#-instalación) &nbsp;·&nbsp;
[Funciones](#-funciones) &nbsp;·&nbsp;
[Teclas](#-teclas) &nbsp;·&nbsp;
[Línea de comandos](#-línea-de-comandos) &nbsp;·&nbsp;
[Preguntas](#-preguntas)

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/tour-phone.webp">
  <img src="docs/img/es/tour.webp" alt="Orbit abre, un proyecto se encuentra escribiendo, y después vienen sus cambios y su historial" width="100%">
</picture>

<sub>Encontrar un proyecto, ver qué cambió, mirar su historial.</sub>

</div>

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/problem-dark.svg"><img src="docs/img/icons/problem-light.svg" alt="" width="26" align="absmiddle"></picture> El problema

| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/terminal-dark.svg"><img src="docs/img/icons/terminal-light.svg" alt="" width="36" align="absmiddle"></picture><br>Cada proyecto se inicia distinto | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/folder-dark.svg"><img src="docs/img/icons/folder-light.svg" alt="" width="36" align="absmiddle"></picture><br>Quedan cosas a medias | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/branch-dark.svg"><img src="docs/img/icons/branch-light.svg" alt="" width="36" align="absmiddle"></picture><br>Volver atrás con Git da miedo |
|:---:|:---:|:---:|
| <code>npm run dev</code> en uno, <code>cargo run</code> en otro, un script en el siguiente. Después de un mes hay que volver a buscarlo. | Cambios sin guardar, commits que nunca se subieron, un test que falla. Con muchas carpetas, cuesta acordarse de dónde. | Deshacer cambios o volver a un commit viejo borra cosas, y el comando no dice cuáles. |

Un editor ayuda con el proyecto que está abierto. Orbit es para el momento anterior: elegir en qué trabajar, ver cómo quedó, y hacer lo de siempre sin acordarse de cómo lo hace cada proyecto.

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/what-dark.svg"><img src="docs/img/icons/what-light.svg" alt="" width="26" align="absmiddle"></picture> Qué hace

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/how-phone.svg">
  <img src="docs/img/es/how.svg" alt="package.json, Cargo.toml, go.mod y otros entran en Orbit y salen como las mismas cinco tareas" width="100%">
</picture>

No hay nada que configurar. Un `package.json` dice cómo se inicia y cómo se prueba un proyecto de Node.js, y un `Cargo.toml` dice lo mismo para Rust. Orbit lee esos archivos y los convierte en un menú con las mismas cinco opciones: iniciar, tests, compilar, revisar e instalar.

Si un repositorio tiene un `backend` y un `frontend`, encuentra las tareas de los dos. En Python usa por su cuenta el entorno virtual del proyecto. Cuando elige mal un comando, lo cambias en los ajustes del proyecto o agregas el tuyo.

<details>
<summary><b>Las 19 tecnologías que reconoce</b></summary>

| Tecnología | Qué busca |
|---|---|
| Python | `pyproject.toml`, `requirements.txt`, `main.py`, `manage.py`, pytest o unittest, uv, Poetry, poe, pdm |
| Node.js | los scripts de `package.json`, con npm, pnpm, Yarn o Bun, el que use el proyecto |
| Rust, Go, Zig, Swift | `Cargo.toml`, `go.mod` (y cada `cmd/`), `build.zig`, `Package.swift` |
| Java y Kotlin | `pom.xml`, `build.gradle`, Spring Boot, y el `mvnw` o `gradlew` del proyecto |
| .NET, PHP, Ruby, Elixir, Dart | `*.csproj`, `composer.json`, Laravel, `Gemfile`, Rails, `mix.exs`, Phoenix, `pubspec.yaml`, Flutter |
| Deno, C y C++ | las tareas de `deno.json`, `CMakeLists.txt` |
| Make, just, Docker Compose | los objetivos del `Makefile`, las recetas del `justfile`, `compose.yaml` |
| Una página web | `index.html`: la sirve y abre el navegador |

Sin ninguno de esos archivos, dice en qué lenguaje está la mayor parte del código, y el resto del menú funciona igual.

</details>

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/install-dark.svg"><img src="docs/img/icons/install-light.svg" alt="" width="26" align="absmiddle"></picture> Instalación

<details open>
<summary><b>Windows</b></summary>

Descarga [orbit-windows-x64.zip](https://github.com/wolkowyski/orbit-term/releases/latest/download/orbit-windows-x64.zip), descomprímelo y abre `orbit.exe`. No hace falta tener Python.

No está firmado, así que la primera vez Windows puede mostrar un aviso: elige *Más información → Ejecutar de todas formas*. La suma SHA-256 de cada archivo está en [Releases](https://github.com/wolkowyski/orbit-term/releases/latest).

Para tenerlo como comando en cualquier terminal, con Python 3.11 o más nuevo:

```powershell
py -m pip install --user pipx
py -m pipx install git+https://github.com/wolkowyski/orbit-term
py -m pipx ensurepath
```

</details>

<details>
<summary><b>Linux</b></summary>

No hace falta tener Python.

```bash
curl -LO https://github.com/wolkowyski/orbit-term/releases/latest/download/orbit-linux-x64.tar.gz
tar xzf orbit-linux-x64.tar.gz
./orbit-linux-x64/orbit
```

Para tenerlo como comando, enlázalo desde una carpeta de tu `PATH`:

```bash
mkdir -p ~/.local/bin
ln -s "$PWD/orbit-linux-x64/orbit" ~/.local/bin/orbit
```

Es para PC de 64 bits con glibc 2.35 o más nueva. Cada cambio se prueba en Ubuntu 22.04 y Debian 12. En otros, `pipx install git+https://github.com/wolkowyski/orbit-term` funciona con Python 3.11.

</details>

<details>
<summary><b>macOS</b></summary>

```bash
brew install pipx
pipx install git+https://github.com/wolkowyski/orbit-term
```

</details>

<details>
<summary><b>Desde el código</b></summary>

```bash
git clone https://github.com/wolkowyski/orbit-term.git
cd orbit-term
python main.py
```

</details>

La primera vez, elige **Buscar en una carpeta** y Orbit agrega todos los proyectos que encuentra adentro. Habla español e inglés, y arranca en el idioma de tu computadora. Git es opcional: sin él funciona todo menos su menú.

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/features-dark.svg"><img src="docs/img/icons/features-light.svg" alt="" width="26" align="absmiddle"></picture> Funciones

### ¿Qué dejé a medias?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/home-phone.webp">
  <img src="docs/img/es/home.webp" alt="La primera pantalla: el logo, siete proyectos con cómo está cada uno, debajo las propiedades del marcado, y lo demás que se puede hacer" width="100%">
</picture>

La primera pantalla dice cómo está cada proyecto: con qué está hecho, su rama, los cambios sin guardar, los commits que no subiste y si fallaron los últimos tests. Los que abriste último van primero. Debajo de la lista están las propiedades del marcado: su último commit, una barra por cada una de sus últimas doce semanas, cómo arranca y dónde está. Escribe parte de un nombre o un lenguaje para filtrar, y `Ctrl+K` encuentra cualquier proyecto, acción o ajuste.

### ¿Qué puedo hacer con este?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/project-phone.webp">
  <img src="docs/img/es/project.webp" alt="El menú de un proyecto: doce opciones en tres tarjetas, para trabajar, para Git y para el proyecto, y sus propiedades" width="100%">
</picture>

Todos los proyectos abren con el mismo menú, y cada opción dice qué comando corre. Los números no cambian, así que a los pocos días `1` y `Enter` inician cualquiera. En una ventana chica el menú se acomoda en lugar de cortarse.

Un programa también puede abrirse en su propia terminal. Vuelve o cierra Orbit cuando quieras: el programa sigue. Mientras tanto, todas las pantallas dicen arriba a la derecha cuántos hay en marcha, y con el mouse ahí (o con `F2`) ves hace cuánto y puedes terminarlos. El que falla queda ahí en rojo hasta que quites el aviso.

### ¿Qué test falló, y dónde?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/tests-phone.webp">
  <img src="docs/img/es/tests.webp" alt="141 tests llenan filas de puntos. Uno se pone rojo, y aparecen su motivo y su línea" width="100%">
</picture>

Cada archivo es una fila y cada test un punto que se pone verde o rojo mientras corren. Cuando uno falla, el motivo y la línea aparecen debajo de la lista, para copiarlos, abrir el test en tu editor o repetir solo los que fallaron.

Al final, *Uno por uno* tiene los que fallaron, los que pasaron o todos juntos, cada uno con su error y su código.

Entiende unittest, pytest, `cargo test`, `go test`, Jest, Vitest, Mocha y `node --test`. Con cualquier otra herramienta ves su salida a medida que llega.

### ¿Cómo era ese comando de Git?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/git-phone.webp">
  <img src="docs/img/es/git.webp" alt="El menú de Git, con una pestaña para cada cosa: cambios, historial, ramas, GitHub, versiones y el repositorio" width="100%">
</picture>

No hay que acordarse de ninguno. Las opciones están escritas como lo que quieres hacer, y las que pueden hacer perder trabajo están en rojo. Guardar, subir y traer cambios están en el menú del proyecto, y las demás opciones están aquí, con una pestaña para cada cosa. Arriba está cómo quedó el repositorio, y un botón propone lo que falta: guardar, subir o traer.

### ¿Qué entra en este commit?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/changes-phone.webp">
  <img src="docs/img/es/changes.webp" alt="Dos archivos cambiados y marcados, con el diff del primero" width="100%">
</picture>

Los archivos están a la izquierda, y a la derecha lo que cambió en el marcado. Marca los que quieras con la barra espaciadora, y guarda o deshaz solo esos. Si una unión de ramas deja conflictos, Orbit los recorre archivo por archivo.

### ¿Cómo vuelvo atrás?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/history-phone.webp">
  <img src="docs/img/es/history.webp" alt="El historial con una rama dibujada como rieles y una línea de tiempo arriba" width="100%">
</picture>

El historial dibuja las ramas como rieles, con las versiones y los commits que no subiste. Elige uno y aprieta `V`: Orbit deja el proyecto como estaba en ese momento, en un commit nuevo, así también puedes volver.

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/states-phone.svg">
  <img src="docs/img/es/states.svg" alt="Lo que está sin guardar se puede apartar, guardar en un commit o deshacer. Lo deshecho va a la papelera y vuelve de ahí" width="100%">
</picture>

Antes de borrar algo, Orbit guarda una copia. Los archivos, commits y ramas que deshaces o borras quedan 14 días en su papelera, y una acción que no se puede deshacer te pide escribir una palabra antes.

### ¿Qué trae esta versión?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/release-phone.webp">
  <img src="docs/img/es/release.webp" alt="La ventana que publica la versión 1.5.0, con lo nuevo y lo corregido" width="100%">
</picture>

Orbit propone el número a partir de tus commits, lo escribe donde el proyecto lo guarda y prepara las notas. Si hay un `CHANGELOG.md`, también las agrega ahí. Después hace el commit y la etiqueta, y los sube si quieres.

### ¿Dónde estaba ese archivo?

<picture>
  <source media="(max-width: 600px)" srcset="docs/img/es/files-phone.webp">
  <img src="docs/img/es/files.webp" alt="El explorador de archivos con uno encontrado escribiendo, y su código al lado" width="100%">
</picture>

Alcanza con unas letras de la ruta. El código aparece al lado de la lista, con los colores de su lenguaje, y `Enter` lo abre en tu editor. El mismo menú busca un texto en todo el proyecto y lista los TODO.

### Y además

<table><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/packages-dark.svg"><img src="docs/img/icons/packages-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Paquetes</b></td><td>Agregar uno viendo antes qué es, quitar los que marques y actualizar los que quedaron viejos.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/github-dark.svg"><img src="docs/img/icons/github-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>GitHub</b></td><td>Pull requests, issues y comprobaciones, con GitHub CLI instalado.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/clean-dark.svg"><img src="docs/img/icons/clean-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Liberar&nbsp;espacio</b></td><td>Encuentra cachés, compilaciones y <code>node_modules</code>, con su tamaño. Nunca toca un archivo que Git guarda.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/activity-dark.svg"><img src="docs/img/icons/activity-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Tu&nbsp;actividad</b></td><td>Un año de commits en todos tus proyectos, día por día.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/notes-dark.svg"><img src="docs/img/icons/notes-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Pendientes</b></td><td>Lo que falta y lo que está hecho en cada proyecto, guardado fuera del repositorio.</td></tr><tr><td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/dev-dark.svg"><img src="docs/img/icons/dev-light.svg" alt="" width="22" align="absmiddle"></picture> &nbsp;<b>Herramientas</b></td><td>Qué programa tiene cada puerto, qué hay de nuevo en GitHub en todos tus proyectos, cuánto espacio pueden liberar y si hay una versión nueva de Orbit.</td></tr></table>

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/keys-dark.svg"><img src="docs/img/icons/keys-light.svg" alt="" width="26" align="absmiddle"></picture> Teclas

Todo se puede hacer también con el mouse: las barras se arrastran (despacio, línea por línea), un clic en un nombre de la línea de arriba vuelve a ese lugar, y un clic en una dirección la abre en el navegador, después de preguntar.

| Tecla | Qué hace |
|---|---|
| Flechas y `Enter`, o un número y `Enter` | elegir; izquierda y derecha pasan a la otra columna o pestaña |
| Cualquier palabra | filtrar la lista; el cuadro tiene las teclas de cualquier otro: `Ctrl` con las flechas, `Ctrl+A`, `Ctrl+Z`… |
| `Tab` | ir a los botones, o a la pestaña siguiente |
| `Ctrl+K` | encontrar cualquier acción, ajuste o proyecto |
| `Ctrl+F` en la lista | marcar un favorito |
| `Shift` y las flechas, o la rueda | mover lo que está al lado de una lista |
| `Esc` | borrar lo escrito, volver al mouse, o salir de la pantalla |
| `F2` | los programas en marcha |
| `F1` | todas las teclas |

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/terminal-dark.svg"><img src="docs/img/icons/terminal-light.svg" alt="" width="26" align="absmiddle"></picture> Línea de comandos

Para cuando no hace falta la pantalla. `--run` y `--test` terminan con el código del programa, así que también sirven dentro de un script.

```bash
orbit solar              # abrir un proyecto
orbit solar --run        # iniciarlo acá, sin abrir Orbit
orbit solar --run lint   # una de sus tareas
orbit --test             # los tests de esta carpeta
orbit --list             # todos los proyectos, con su estado
orbit --add              # agregar esta carpeta
```

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/themes-dark.svg"><img src="docs/img/icons/themes-light.svg" alt="" width="26" align="absmiddle"></picture> Temas

<img src="docs/img/themes.webp" alt="La primera pantalla en seis temas: Graphite, Night, Light, Ember, Forest y Sakura" width="100%">

Hay doce. Al elegir uno se ve en toda la pantalla, y *Aplicar* lo deja puesto. Se ven igual en cualquier terminal, porque Orbit pinta sus propios colores y su propio fondo; si prefieres ver el tuyo atrás, se apaga en los ajustes, y el tema Terminal usa los colores de tu terminal. Todos tienen un contraste de 4,5 o más, y se respeta `NO_COLOR`. Si la tuya muestra colores raros, `ORBIT_COLORS=256` usa menos. Un tema es un archivo de colores, así que puedes escribir el tuyo.<br><br>En los ajustes también se pueden sacar el logo, las animaciones o los textos de ayuda.

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/how-dark.svg"><img src="docs/img/icons/how-light.svg" alt="" width="26" align="absmiddle"></picture> Cómo está hecho

Orbit está escrito en Python, solo con su biblioteca estándar. Dibuja las pantallas por su cuenta, le pregunta a Git ejecutando `git`, y aprende lo que un proyecto puede hacer leyendo sus archivos.

Abre en una décima de segundo. Tus proyectos se leen de fondo, y cada tecla escribe solo las líneas que cambiaron. En un repositorio con 51.000 commits y 60 ramas, el historial abre en 88 ms y la lista de ramas en 47 ms.

<details>
<summary><b>Cómo se midió</b></summary>

En un Ryzen 5 7600 con Windows 11 y Python 3.14, con un repositorio inventado. Cada número es la mediana de varias corridas, desde la tecla hasta la pantalla dibujada.

</details>

[docs/architecture.md](docs/architecture.md) tiene los diagramas de cada parte, y dónde tocar para agregar una tecnología, una acción, un idioma o un tema. Está en inglés.

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/questions-dark.svg"><img src="docs/img/icons/questions-light.svg" alt="" width="26" align="absmiddle"></picture> Preguntas

<details>
<summary><b>¿Escribe algo dentro de mis proyectos?</b></summary>

Solo lo que le pides, como un commit o un número de versión. Tu lista y tus ajustes están en tu carpeta de usuario: `%APPDATA%\Orbit` en Windows, `~/.config/Orbit` en Linux y macOS.

</details>

<details>
<summary><b>¿Manda algo a algún lado?</b></summary>

No. Las únicas conexiones son las que hacen Git, `gh` o tu gestor de paquetes cuando se las pides.

</details>

<details>
<summary><b>¿Cómo lo actualizo o lo quito?</b></summary>

Para actualizarlo, descárgalo de nuevo y descomprímelo en el mismo lugar; tu lista y tus ajustes se conservan. Con pipx, `pipx upgrade orbit-term`. Para quitarlo, borra su carpeta y la de los ajustes.

</details>

<details>
<summary><b>¿Reemplaza a mi editor o a lazygit?</b></summary>

No. Para un rebase complejo o un commit línea por línea, usa Git directamente o algo como [lazygit](https://github.com/jesseduffield/lazygit).

</details>

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/dev-dark.svg"><img src="docs/img/icons/dev-light.svg" alt="" width="26" align="absmiddle"></picture> Contribuir

```bash
python tests/run.py                # todos los tests, varios archivos a la vez
python tools/demo.py --lang es     # Orbit con siete proyectos inventados
```

Los tests aprietan teclas y hacen clic en una terminal simulada, y usan repositorios temporales: nunca tocan los tuyos. Corren en Windows, Linux y macOS con cada cambio. Si algo falla o falta una tecnología, [abre un issue](https://github.com/wolkowyski/orbit-term/issues).

## <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/icons/license-dark.svg"><img src="docs/img/icons/license-light.svg" alt="" width="26" align="absmiddle"></picture> Licencia

[MIT](LICENSE) © Braian Leonel Wolkowyski

Orbit empezó como **Pykito Menu**, un menú de terminal para proyectos de Python de [disruptedtag](https://github.com/disruptedtag), y lo configurado con ese nombre sigue funcionando. La descarga incluye Python, con la [licencia PSF](https://docs.python.org/3/license.html).

<sub>Las imágenes muestran el programa real con proyectos inventados, a su velocidad real.</sub>
