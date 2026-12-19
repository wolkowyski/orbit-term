# Cómo funciona Orbit por dentro

Orbit es un programa de terminal hecho solo con lo que trae Python. Esta página explica cómo está armado con
seis diagramas: las capas del código, el mapa de pantallas, el recorrido de una tecla, cómo se dibuja cada
pantalla, cómo funcionan las pruebas y cómo se ven en vivo.

## 1. Las capas del código

Cada carpeta de `menu/` hace una sola cosa. Las de arriba usan a las de abajo, nunca al revés: las pantallas
no saben nada de Git, y Git no sabe cómo se dibuja una pantalla.

```mermaid
flowchart TB
    main["main.py<br/>abre el programa"] --> app

    subgraph programa["El programa"]
        app["app.py<br/>lista de proyectos, menú del proyecto, Ctrl+K"]
        settings["app_settings.py<br/>tema, idioma, animación"]
        actions["actions.py<br/>registro de todas las acciones"]
    end

    subgraph funciones["Lo que hace"]
        git["git/<br/>commits, ramas, zips, historial gráfico,<br/>GitHub, papelera"]
        project["project/<br/>ajustes, entornos, ejecutar, panel"]
        tools["tools/<br/>tests en vivo y sus resultados"]
    end

    subgraph pantalla["Cómo se ve"]
        ui["ui/<br/>menús, preguntas, visor, panel tablero,<br/>inicio, transición deslizar"]
        term["term/<br/>teclado y ratón de Windows y Linux/macOS"]
    end

    subgraph datos["Datos"]
        core["core/<br/>proyectos.json, ajustes.json, recientes,<br/>papelera"]
        lang["lang/es · lang/en<br/>todos los textos"]
        themes["themes/<br/>paletas de color"]
        assets["assets/<br/>el logo"]
    end

    app --> settings & actions
    actions --> git & project & tools
    git & project & tools --> ui
    settings --> ui
    ui --> term
    git & project & app --> core
    ui --> lang & themes & assets
```

## 2. El mapa de pantallas

Desde la lista de proyectos se llega a todo en pocos pasos. `Ctrl+K` abre «Buscar en todo» desde cualquier
menú de un proyecto, y lo usado hace poco aparece primero. Cada menú entra deslizando desde el lado al que vas:
hacia adentro desde la derecha, de vuelta desde la izquierda.

```mermaid
flowchart LR
    inicio(["Animación de inicio"]) --> lista
    lista["Tus proyectos"] --> proyecto["Menú del proyecto<br/>con el panel tablero arriba"]
    lista --> nuevo["Añadir proyecto<br/>paso a paso o traído de GitHub"]
    lista --> herramientas["Herramientas<br/>pruebas de Orbit"]
    lista --> ajustesOrbit["Ajustes de Orbit<br/>tema · idioma · animación · transiciones"]

    proyecto --> iniciar["Iniciar programa"]
    proyecto --> tests["Tests en vivo<br/>puntos por grupo"]
    proyecto --> git["Menú de Git"]
    proyecto --> ajustes["Ajustes del proyecto"]
    proyecto --> buscar["Buscar en todo · Ctrl+K"]

    git --> versiones["Versiones<br/>commit, tag, zip"]
    git --> cambios["Cambios sin guardar"]
    git --> historial["Historial gráfico<br/>rieles y cinta de tiempo"]
    git --> ramas["Ramas<br/>crear, cambiar, fusionar"]
    git --> github["GitHub<br/>subir, traer, conectar"]
    git --> papelera["Papelera<br/>14 días para recuperar"]
    git --> mantenimiento["Mantenimiento"]
```

## 3. El recorrido de una tecla

Una tecla o un clic llega desde la terminal ya traducido a un evento igual en todos los sistemas. La pantalla
decide qué hacer y, cuando termina, el programa corre la acción elegida.

```mermaid
sequenceDiagram
    autonumber
    participant T as Terminal (term/)
    participant L as Bucle de pantalla (ui/screen.py)
    participant S as Pantalla (por ejemplo un menú)
    participant A as app.py
    participant X as Acción (por ejemplo Hacer commit)

    T->>L: Key("down") o Mouse(x, y, "press")
    L->>S: on_key / on_mouse, con la línea que está bajo el ratón
    S-->>L: marca otra opción o termina con la elegida
    L->>L: vuelve a dibujar (solo si algo cambió)
    L-->>A: devuelve la opción elegida
    A->>X: actions.run("git:commit")
    X->>T: preguntas y mensajes con las mismas piezas de ui/
    X-->>A: listo, se vuelve al menú
```

## 4. Cómo se dibuja una pantalla

Ninguna pantalla escribe en la terminal. Cada una entrega sus líneas y dónde se puede hacer clic; una sola pieza
se encarga del scroll y otra de pintar, recortando cada fila para que nunca pase a la línea de abajo.

```mermaid
flowchart LR
    render["Pantalla.render()<br/>líneas + zonas de clic"] --> frame["Frame<br/>encabezado y pie fijos"]
    frame --> viewport["Viewport<br/>scroll y rueda del ratón"]
    viewport --> painter["Painter<br/>recorta cada fila al ancho<br/>y pinta el fondo del tema"]
    painter --> terminal["Terminal"]
    tema["themes/*.json"] -.-> painter
    textos["lang/*/*.json"] -.-> render
```

## 5. Cómo funcionan las pruebas

Las pruebas no usan tu terminal ni tus archivos. Simulan teclas, clics y arrastres sobre una terminal falsa que
recuerda lo que se dibujó, y las de Git trabajan en repositorios temporales que se borran solos. Se corren
con un comando, desde **Herramientas** o solas en GitHub cada vez que se sube algo.

```mermaid
flowchart TB
    comando["python tools/tests/run_tests.py"] --> discover["unittest busca test_*.py"]
    herramientas["Herramientas en el menú"] --> comando
    actions["GitHub Actions<br/>Windows · Linux · macOS"] --> comando

    discover --> casa["Carpeta temporal como «casa»<br/>Git, proyectos y ajustes de prueba"]
    discover --> falsa["FakeTerminal<br/>teclas y clics guionados"]
    discover --> repos["TempRepo<br/>repositorios de Git temporales"]
    falsa --> emulador["ScreenEmulator<br/>lo que se vería en pantalla"]

    emulador & repos & casa --> resultados["Resultados en palabras simples<br/>qué falló y por qué"]
    resultados --> fallos["ultimos_fallos.json<br/>para repetir solo esos"]
    resultados --> pantalla["Pantalla de resultados en Herramientas"]
    comando --> eventos["--events<br/>un aviso por prueba, para verlas en vivo"]
```

## 6. Los tests en vivo

Mientras los tests corren, el programa que los ejecuta avisa cada paso en una línea que empieza con `@orbit ` seguido de un JSON.
La pantalla de tests en vivo lee esas líneas y pinta un punto por test en su grupo: verde si pasó, rojo si falló
y gris si todavía no corrió. Lo mismo vale para las pruebas de Orbit y para los tests de tus proyectos.

```mermaid
sequenceDiagram
    autonumber
    participant M as Menú (Iniciar tests o Herramientas)
    participant P as Proceso de tests
    participant V as Pantalla en vivo (tools/live_tests.py)

    M->>P: corre run_tests.py --events o el ayudante de unittest
    P-->>V: @orbit {"kind": "plan"}: grupos y cantidad de tests
    loop cada test
        P-->>V: @orbit {"kind": "result"}: grupo, test y resultado
        V->>V: pinta el punto y suma a la barra
    end
    P-->>V: @orbit {"kind": "done"}
    V-->>M: Abrir en el editor, Repetir solo este o Ver detalle
    M->>P: si se pidió, vuelve a correr solo ese test
```

## Dónde tocar para cada cosa

| Quiero... | Archivo |
| --- | --- |
| Cambiar un texto | `menu/lang/es/*.json` y `menu/lang/en/*.json` |
| Sumar un idioma | copiar `menu/lang/es` con otro nombre y traducir |
| Sumar un tema | un `.json` nuevo en `menu/themes` y su nombre en `lang/*/themes.json` |
| Sumar una acción | `actions.register(...)`: aparece en los menús, en Ctrl+K y en recientes |
| Cambiar el logo | `menu/assets/logo.json` (pixel art con colores del tema) |
| Cambiar el panel tablero | `menu/ui/panel.py` y los datos en `menu/project/status.py` |
| Cambiar el dibujo del historial | `menu/git/graph.py` (rieles y cinta) y `menu/git/history_screen.py` |
| Cambiar cuánto dura la papelera | `KEEP_DAYS` en `menu/core/trash.py` |
| Regenerar las capturas | `python tools/capture/scenes.py docs/img --gif` (las imágenes necesitan Pillow) |
