# HOOD Mod Loader 1.5.0-dev — guía para jugadores

**Acceso anticipado · Windows x64 · HOOD 0.14.34.0 / compilación 27172461 de Steam.** El modo cooperativo de Steam es [experimental](MULTIPLAYER-CANDIDATE.md) y aún no se ha verificado con dos cuentas de Steam. El instalador no incluye mods. Utiliza el ZIP oficial de Python embebido, sin una instalación de Python en el sistema. Steam Cloud puede permanecer activado.

[English player guide](PLAYER-GUIDE.md) · [Limitaciones conocidas en inglés](KNOWN-LIMITATIONS.md)

## Instalar y jugar

1. Cierra HOOD. En **HOOD Mod Loader Setup.exe**, selecciona **Install / Update**. El instalador usa una copia local verificada si está disponible. Si no, descarga y verifica el runtime oficial de Python desde Python.org y muestra el progreso. Si falla, verifica la conexión y selecciona **Install / Update** otra vez.
2. Si Setup no detecta el juego, selecciona su carpeta en la biblioteca de Steam desde **Locate HOOD**. Si Windows no permite escribir ahí, mueve HOOD a una biblioteca con permiso de escritura desde Steam. El instalador no modifica permisos.
3. Coloca los ZIP independientes que quieras usar en **mods**, junto a **HOOD.exe**. No los descomprimas. Para actualizar un módulo, reemplaza el ZIP anterior en vez de conservar dos copias del mismo módulo.
4. Inicia HOOD desde Steam y abre **MODS**. Selecciona los módulos y pulsa **Aplicar y reiniciar**. Se pide una sola autorización para los paquetes nuevos o modificados que figuran en la confirmación. Autoriza solo a desarrolladores en quienes confíes: un mod puede ejecutar código y no se ejecuta en un entorno aislado. Una diferencia de versión es un aviso, no una garantía de funcionamiento.

Para jugar sin módulos, desactívalos en **MODS** y reinicia. Para volver al juego completamente original, usa **Recover original** o **Uninstall** en el instalador. El instalador y **Backups** están en inglés; las interfaces del loader dentro de HOOD usan el idioma del juego y recurren al inglés si no hay traducción.

## Ranuras y respaldos

| En la ranura | Significado |
| --- | --- |
| **Sin mods** | El historial registrado indica explícitamente que no se usaron mods. |
| **2 mods · 1 faltante** | Se registraron dos módulos y uno no está disponible para esta sesión. Un módulo instalado pero inactivo tampoco está disponible. |
| **Historial de mods desconocido** | El loader no puede verificar qué módulos se usaron. No significa que la partida sea vanilla. |
| **Versión distinta** | Un módulo instalado que se usó en la partida declara una versión diferente del juego. Es un aviso; no impide cargar. |

El primer uso con el loader de una partida sin historial conocido puede crear un respaldo local sin mostrar un aviso. Si faltan mods o un historial previo ya no está disponible o no se puede leer, puede aparecer una advertencia. Lee los riesgos: **Volver** regresa al selector; **Continuar** puede afectar tu progreso. Si se verificó un respaldo, la advertencia muestra la ranura, la fecha y hora local y el motivo. Selecciona **Mostrar detalles del respaldo** para ver el nombre real del archivo y la carpeta.

Después de instalar, **Backups** usa el runtime local verificado, incluso tras desinstalar el loader si se conserva la caché privada. **Backups** nunca descarga dependencias. Si faltan ambas copias locales o no se pueden verificar, ejecuta **Install / Update** para preparar o reparar el runtime primero. Antes de restaurar, cierra HOOD en todos los dispositivos y espera a que Steam termine de sincronizar. Si Steam informa un conflicto, no avances hasta identificar qué copia quieres conservar. Si la ranura está ocupada, el instalador la respalda antes de reemplazarla. Steam puede subir la partida restaurada en su próxima sincronización normal.

## Actualizar, recuperar y verificar

- Para actualizar desde 1.4.4, usa la misma carpeta del loader. Antes del primer arranque con 1.5.0-dev, mueve fuera de `mods` los archivos ZIP de los módulos habilitados que todavía no se hayan verificado con la nueva compilación.
- Usa **Install / Update** para actualizar una instalación anterior de HOOD Modular. El nuevo nombre público es **HOOD Mod Loader**; conserva el almacenamiento, los respaldos y las autorizaciones existentes. El cambio de nombre por sí solo no exige volver a autorizar ZIP que no cambiaron.
- **Recover original** retira solo el arranque verificado del loader. **Uninstall** también quita los archivos verificados del loader. Ambas opciones conservan los ZIP, las partidas y los respaldos. El instalador no reemplaza ni fusiona archivos de arranque ajenos.
- Compara el SHA-256 del archivo descargado con **SHA256SUMS.txt**. En la carpeta de la versión, puedes ejecutar en PowerShell `Get-FileHash -Algorithm SHA256 -LiteralPath '.\HOOD Mod Loader Setup.exe'`. Los hashes verifican la integridad del archivo, no la identidad de quien lo publica. El instalador no está firmado; verifica su procedencia y no desactives la seguridad de Windows.
