# Política de privacidad

Última actualización el 21 de noviembre de 2026.

Traducción de cortesía; prevalece la versión en inglés.

Esta página explica qué guarda {{ site_name }} sobre ti, para qué, durante cuánto tiempo y qué puedes hacer al respecto. Describe lo que el sitio hace realmente.

## Quién es responsable {#controller}

Operador de {{ site_name }} y responsable del tratamiento de tus datos: **{{ legal_operator_name }}**.
Preguntas o solicitudes: [{{ legal_contact_email }}](mailto:{{ legal_contact_email }}).

## Qué guardamos y por qué {#data}

**Cuando inicias sesión con GitHub.** GitHub nos envía:

- el id de tu cuenta, tu login, nombre, biografía, enlace al avatar y los demás campos públicos de tu perfil de GitHub;
- las direcciones de correo de tu cuenta de GitHub.

Solo pedimos a GitHub dos permisos: `read:user` y `user:email`. A través de tu cuenta nunca obtenemos acceso a tus repositorios, ni privados ni públicos. No guardamos tu token de acceso de GitHub después de iniciar sesión. Necesitamos estos datos para crear tu cuenta y reconocerte la próxima vez (ejecución de nuestro acuerdo contigo). Tu login de GitHub se actualiza en cada inicio de sesión, así que tu perfil siempre enlaza a tu cuenta actual de GitHub.

**Tu perfil.** Nombre de usuario, nombre visible, descripción breve, «Acerca de», ubicación, un estado (por ejemplo, «Abierto a trabajo»), hasta 10 habilidades, hasta 6 enlaces, proyectos fijados y tu idioma. Todo salvo el nombre de usuario es opcional. El nombre visible y «Acerca de» empiezan con tu nombre y tu biografía de GitHub; puedes cambiarlos o quitarlos en Ajustes. También guardamos la dirección de tu imagen de GitHub, solo para que «Usar mi imagen de GitHub» pueda copiarla; nunca se muestra. Tu nombre de usuario, nombre visible, descripción breve, «Acerca de», ubicación, estado, habilidades, enlaces, proyectos fijados, usuario de GitHub y el mes en que te uniste son **públicos**.

**Foto de perfil y portada.** Puedes subir una foto y una imagen de portada ancha, o copiar una vez tu imagen de GitHub. Cada imagen se vuelve a codificar (la foto a 512×512, la portada a 1500×500), lo que elimina metadatos ocultos como la ubicación GPS, recibe un nombre de archivo aleatorio y se guarda en nuestro almacenamiento: las páginas nunca cargan tu foto desde GitHub. Ambas son **públicas**. Cuando quitas o reemplazas una, o eliminas tu cuenta, el archivo se borra; las copias quedan en las copias de seguridad hasta 14 días. Sin foto, se muestran tus iniciales.

**Tu dirección de correo.** Se guarda con tu cuenta y solo la ve nuestro equipo. Nunca se muestra en el sitio. Mientras las notificaciones por correo estén desactivadas en el sitio, el único correo que envía es un aviso a nuestro equipo sobre un mensaje de soporte. Cuando estén activadas, te enviamos a esta dirección (o a otra que confirmes en Ajustes → Notificaciones) los correos descritos más abajo en «Correos nuestros». También la usamos para contactarte sobre tu cuenta, una denuncia o un mensaje de soporte.

**Tus proyectos.** Todo lo que introduces: nombre, lema, descripción, enlaces, etiquetas, las herramientas de IA que dices haber usado (se muestran como declaradas por el autor), capturas de pantalla y entradas del registro de desarrollo. Los proyectos publicados son públicos; los borradores solo los ven tú y nuestro equipo. Las capturas de pantalla se recodifican al subirlas, lo que elimina metadatos ocultos como los datos de la cámara o la ubicación GPS.

Puedes publicar cómo creaste tu proyecto: qué problema resuelve, cómo usaste la IA, qué fue lo más difícil y cuánto tardaste. Marcamos estos datos como declarados por ti. Guardamos el número total de commits de la rama predeterminada y la fecha de comprobación para mostrar la proporción asociada con tu cuenta de GitHub. Si el equipo destaca un proyecto, registramos la selección y la fecha. Guardamos en caché imágenes para compartir, creadas a partir de datos públicos del proyecto y del perfil, y eliminamos esos archivos al borrar el proyecto o la cuenta.

**Comprobaciones de la prueba.** Para conceder sellos comprobamos los hechos nosotros mismos (nuestro interés legítimo en mostrar pruebas en las que se pueda confiar):

- *Repo owner:* consultamos la API pública de GitHub sobre el repositorio que enlazas y lo comprobamos de nuevo cada semana. La lista de otros colaboradores de GitHub se lee durante la comprobación y no se guarda. Guardamos:
    - su id, el id de la cuenta de su propietario, si es tuyo, su fecha de creación y su campo Website;
    - el primer commit de su historial (id y fecha);
    - tu número de commits, las fechas de tu primer y último commit y el número de semanas con commits tuyos;
    - el estado de una revisión manual, cuando hace falta;
    - si se encontró el archivo de verificación, cuando lo usas para un repositorio de una organización.
- *Domain verified:* consultamos los registros DNS del dominio de tu proyecto o descargamos su página para encontrar tu token de verificación.
- *Steady:* solicitamos la dirección de tu proyecto cada pocas horas y guardamos si respondió y con qué rapidez. Estas comprobaciones se conservan **90 días**.

Los resultados se muestran en la página pública de tu proyecto.

**Seguimientos y me gusta.** Guardamos a quién sigues y qué proyectos te gustan. Los demás solo ven los totales, no las listas.

**Denuncias y moderación.**

- Si denuncias un proyecto, un perfil o una entrada del registro de desarrollo, guardamos el motivo y los detalles que escribas.
- Las denuncias las ven los moderadores (personas con la insignia de moderador) y el equipo. Para decidir, también ven el contenido denunciado y el historial de la persona denunciada en {{ site_name }}: cuándo se unió, sanciones anteriores, otras denuncias sobre ella y proyectos retirados. Las páginas de moderación no muestran direcciones de correo.
- A la persona denunciada nunca se le dice quién la denunció.
- Cuando los moderadores actúan, guardamos la decisión y su motivo. Un proyecto retirado conserva su contenido y el motivo (solo lo ves tú, los moderadores y el equipo). Los campos del perfil que se vacían (foto y portada, titular y «Sobre mí», o enlaces) se borran. Los silencios y bloqueos se guardan con su motivo, inicio y fin.
- Ves el motivo en un aviso en el sitio, que guardamos hasta que eliminas tu cuenta. Las decisiones sobre ti y estos avisos están incluidos en «Descargar mis datos».
- Para recurrir una decisión, escribe a [{{ contact_email }}](mailto:{{ contact_email }}).

**Comunidad.** Cuando publicas en la comunidad guardamos:

- tus hilos: sección, título, texto, fechas y si un hilo fue editado, fijado, cerrado o retirado;
- tus respuestas: texto y a qué publicación responden;
- las imágenes que adjuntas. Se recodifican como las capturas de pantalla: se eliminan los metadatos ocultos, como la ubicación GPS, los nombres de archivo son aleatorios y guardamos una copia de hasta 1600 px y una miniatura de 640 px en nuestro almacenamiento.

Las publicaciones, sus imágenes, su número de votos y tu nombre de usuario en ellas son **públicos**. También guardamos tus votos; nadie ve quién votó qué, ni en el sitio ni en el panel de administración.

Cuando eliminas una publicación, su texto e imágenes se borran al momento. El título de un hilo se queda mientras haya respuestas de otras personas debajo, y se muestra como «[eliminado]». Cuando los moderadores retiran una publicación, sus imágenes se borran al momento y su texto se guarda con el motivo, visible solo para ti, los moderadores y el equipo. Los moderadores ven las publicaciones denunciadas junto con el historial de su autor, como en otras denuncias.

**Avisos de respuestas.** Cuando alguien responde a tu hilo o a tu respuesta, guardamos un aviso para ti (qué respuesta, cuándo y cuándo abriste la lista), además de la hora del aviso sin leer más reciente, para que el menú pueda mostrar una marca. Solo tú los ves. Se eliminan a los **90 días** o con tu cuenta. Nunca los enviamos por correo.

**Evasión de bloqueos.** Cuando se bloquea una cuenta, guardamos un hash unidireccional con sal de su id de usuario de GitHub (nunca el id), con el motivo y la fecha de fin. Solo sirve para reconocer la misma cuenta de GitHub si vuelve a registrarse durante el bloqueo. Se borra cuando el bloqueo termina o se levanta, también si la cuenta bloqueada se eliminó entretanto.

**Aceptación de los Términos.** Guardamos qué versión de los Términos aceptaste y cuándo.

**Registro de auditoría.** Llevamos un registro interno de los cambios de sellos, las acciones de moderación y las eliminaciones de cuentas, para poder revisar las decisiones más adelante. Solo nuestro equipo puede verlo.

**Registros de la aplicación.** Los registros de nuestra aplicación contienen el método de solicitud, una ruta con los datos ocultos, el estado, tamaño y duración de la respuesta y errores depurados. No contienen direcciones IP, datos del navegador, nombres de usuario, parámetros de consulta ni contenido de formularios.

**Registro de errores.** Cuando algo falla, la aplicación escribe una entrada corta en un archivo de errores de nuestro servidor. La entrada contiene:

- la hora y un número de referencia aleatorio (el que aparece en la página de error);
- el método de la solicitud y la dirección de la página sin lo que va después de `?`, con los nombres de usuario sustituidos por `[user]`;
- el estado de la respuesta y la parte del código que falló;
- el mensaje técnico de error, sin direcciones de correo, direcciones IP ni nada que parezca una contraseña o una clave.

Las páginas no encontradas se escriben en un archivo aparte, cada dirección como mucho una vez por minuto. Estos archivos nunca contienen tu dirección IP, datos del navegador, cookies, lo que escribiste en un formulario, tu correo ni tu nombre de usuario. Cada archivo está limitado a 5 MB más 5 copias anteriores; al llegar al límite se borra la más antigua.

Los registros de enrutamiento de nuestro proveedor de alojamiento web incluyen las direcciones IP de los visitantes. Estos registros y los registros JSON de stdout de la aplicación se conservan en el flujo de registros del proveedor durante un máximo de aproximadamente una semana. Solo el titular de la cuenta de alojamiento puede leer ese flujo. Los registros de la aplicación no incluyen direcciones IP ni datos personales. En el lanzamiento no usamos archivos de registros a largo plazo ni complementos de registro, y nuestro proveedor de DNS no actúa como proxy del tráfico del sitio. Actualizamos esta política antes de añadir un archivo de registros o activar un proxy de tráfico.

**Protección contra abusos.** Para limitar los abusos contamos algunas acciones (por ejemplo, me gusta por hora) en la base de datos del sitio. Cada contador es un número asociado a tu cuenta o a un proyecto, sin dirección IP, y se aplica durante 24 horas como máximo. Después deja de usarse, pero la fila puede permanecer en la base de datos hasta que se limpie. Una excepción: cuando buscas personas sin iniciar sesión, el contador se asocia durante 10 minutos a un hash unidireccional con sal de tu dirección IP (nunca a la dirección misma). Lo que buscas nunca se guarda.

**Publicidad y seguimiento.** No usamos publicidad ni scripts de seguimiento de terceros. Las fuentes se sirven desde nuestro servidor.

**Copias de seguridad.** Cada día hacemos una copia de la base de datos y de las imágenes subidas (capturas, fotos de perfil y portadas) y guardamos cada copia 14 días. Si eliminas tu cuenta, tus datos siguen en esas copias hasta que se reemplaza la última que los contiene, como máximo 14 días después.
**Datos para contratación.** Puedes añadir un estado profesional, una especialidad y una dirección de contacto a tu perfil público. Al indicar un estado o una especialidad, tu perfil aparece en el directorio de creadores. La dirección de contacto solo es pública si la introduces tú. Puede ser un correo electrónico o un enlace. Nunca la obtenemos de tu cuenta de GitHub.

**Historial de sellos.** Guardamos las fechas de la primera obtención, la última confirmación y, cuando corresponda, la pérdida de cada sello hasta que elimines el proyecto o la cuenta. La pestaña de pruebas de tu perfil público muestra las fechas de los sellos vigentes de proyectos publicados. El historial se incluye en la exportación de tus datos.

**Estadísticas para el propietario.** Para mostrarte con qué frecuencia se ven tu perfil y tus proyectos, contamos las visitas a tu perfil, las visitas a cada proyecto y los clics en «Visitar el sitio» y «Contactar». Solo guardamos totales semanales por perfil o proyecto (por ejemplo, «34 visitas al perfil en la semana 47»), nunca quién visitó: ni dirección IP, ni datos del navegador, ni cookie, ni identificador del visitante. Para que una persona cuente una vez al día, el sitio guarda en su caché hasta el final del día un hash unidireccional con sal de la dirección y el navegador del visitante (o del id de la cuenta, si ha iniciado sesión); la sal cambia cada día. No se cuentan tus propias visitas, el equipo, los buscadores y otros bots ni las vistas previas de enlaces. Solo tú ves tus números (Ajustes → Estadísticas). Las visitas las cuenta un pequeño script después de mostrar la página; sin JavaScript solo se cuentan los clics.

**Correos nuestros.** Solo cuando las notificaciones por correo están activadas en el sitio, y solo como elijas en Ajustes → Notificaciones: estado del proyecto (un dominio deja de verificarse, un sitio deja de responder o vuelve a hacerlo, Steady obtenido o perdido; activado por defecto), nuevos seguidores (como mucho un correo al día; desactivado por defecto), un resumen semanal de tus números, tu racha, tus sellos y lo que publicaron las personas que sigues (desactivado por defecto) y novedades de Shipmark (desactivado por defecto). Si indicas otra dirección, le enviamos un enlace de confirmación y solo la usamos después de abrirlo. Cada correo tiene un enlace que desactiva ese tipo sin iniciar sesión. Los correos no contienen píxeles de seguimiento ni enlaces de redirección, así que no sabemos si los abres. Guardamos un registro de cada correo (tipo, dirección, estado, hora) y su texto durante 90 días para enviarlo y reintentarlo si hace falta. Si nuestro servicio de correo informa de que una dirección rebota de forma permanente o de que un correo se marcó como spam, lo anotamos y dejamos de escribir a ella. Los enlaces de confirmación caducan a los 3 días y los de baja a los 90 días. Puedes cambiar tus preferencias en Ajustes en cualquier momento.


## Mensajes al soporte {#support}

Cuando nos escribes con el [formulario de soporte](/support/), guardamos el tema, el asunto, tu mensaje, la dirección de correo que indicas (o la de tu cuenta), la cuenta con la que habías iniciado sesión, el número de referencia de una página de error si vienes de una y hasta 3 archivos adjuntos. Las imágenes se vuelven a codificar como las demás (se eliminan metadatos ocultos como la ubicación GPS); los archivos de texto se guardan como texto. Los adjuntos se guardan en almacenamiento privado que no tiene dirección pública: solo el personal con acceso al buzón de soporte puede descargarlos. Usamos tu correo solo para responderte.

No guardamos tu dirección IP ni datos del navegador con el mensaje. Para limitar el spam, la caché del servidor contiene contadores identificados por un hash unidireccional con sal de tu dirección IP, nunca por la dirección en sí. En producción esta caché usa la base de datos. Un contador se aplica durante un máximo de 24 horas. Las filas caducadas de la caché pueden permanecer en la base de datos hasta su eliminación durante el mantenimiento diario. El hash no se guarda con el mensaje de soporte ni en los registros de la aplicación.

Cuando llega un mensaje, nuestro servidor envía al buzón del equipo un breve aviso en texto plano con tu mensaje y tu correo, a través de nuestro proveedor de correo (ver «Quién más recibe datos»). El personal puede añadir notas internas y poner un estado (nuevo, leído, respondido, cerrado). Leemos cada mensaje, pero no podemos prometer responder a todos. Los mensajes cerrados se eliminan 12 meses después de enviarse; los demás se quedan hasta que se cierran. «Descargar mis datos» incluye los mensajes que enviaste con sesión iniciada, y eliminar tu cuenta los elimina, también los enviados sin sesión desde el correo de tu cuenta.

## Cuánto tiempo lo conservamos {#retention}

- Tu cuenta, perfil, proyectos, seguimientos y me gusta: hasta que los elimines a ellos o a tu cuenta.
- Mensajes de soporte y adjuntos: los cerrados, 12 meses después de enviarse; los demás, hasta que se cierran; con tu cuenta.
- Hilos, respuestas e imágenes de la comunidad: hasta que los elimines o elimines tu cuenta (lo que se queda se explica arriba, en «Comunidad»). Votos: hasta que los retires o elimines tu cuenta.
- Avisos de respuestas: 90 días.
- Foto de perfil y portada: hasta que las quites o reemplaces, o elimines tu cuenta.
- Comprobaciones de disponibilidad: 90 días.
- Decisiones de moderación sobre ti (silencios, bloqueos, proyectos retirados) y avisos: mientras exista tu cuenta; se borran con ella. Las denuncias sobre ti se conservan sin vínculo con tu cuenta, solo con el nombre de ese momento.
- Hash del id de GitHub de una cuenta bloqueada: solo hasta que el bloqueo termine o se levante.
- Sesiones de inicio de sesión: 2 semanas, o hasta que cierres sesión.
- Denuncias que hiciste: se conservan una vez tramitadas. Si eliminas tu cuenta, quedan sin tu nombre.
- Registro de auditoría: se conserva. Las entradas sobre una cuenta eliminada no contienen el nombre de usuario ni el correo.
- Contadores contra abusos: 24 horas como máximo.
- Copias de seguridad: 14 días. Una cuenta eliminada desaparece de ellas en un plazo de 14 días.
- Archivos del registro de errores: hasta que se llenan (5 MB más 5 copias anteriores de 5 MB), luego se borran las entradas más antiguas.
- Registros de enrutamiento del alojamiento y stdout de la aplicación: hasta aproximadamente una semana en el flujo de registros del alojamiento; sin archivo a largo plazo en el lanzamiento.
- Estadísticas para el propietario: totales semanales durante 104 semanas; el hash que cuenta una visita al día, solo hasta el final de ese día.
- Correos que te enviamos (tipo, dirección, estado, texto): 90 días. El registro de qué resúmenes semanales se enviaron: 1 año.

{{ billing_privacy }}

## Quién más recibe datos {#recipients}

- **Los proveedores de alojamiento web y base de datos gestionada** operan la aplicación y almacenan sus registros por nosotros.
- **El almacenamiento de objetos compatible con S3** almacena las imágenes subidas y los adjuntos privados de soporte en nuestro nombre.
- **GitHub** permite el inicio de sesión y proporciona datos de perfiles y repositorios públicos para nuestras comprobaciones. Su propia política de privacidad se aplica a tu uso de GitHub.
- **Un proveedor de servicios de correo** entrega nuestros correos: avisos de soporte a nuestro equipo (con el mensaje y la dirección del remitente) y, cuando las notificaciones están activadas, correos para ti (tu dirección y el contenido del correo). También nos avisa cuando una dirección rebota o denuncia spam.
- **Los servidores DNS y web de tu proyecto** reciben nuestras solicitudes de verificación. Ven la dirección de nuestro servidor, no la del visitante.

No vendemos tus datos ni los compartimos con fines publicitarios.

## Tus derechos {#rights}

- **Ver y descargar tus datos:** en Ajustes → «Descargar mis datos» obtienes un archivo JSON con tu perfil (con tus enlaces, habilidades, proyectos fijados y las direcciones de tu foto y tu portada), tus datos de GitHub, proyectos, registro de desarrollo, me gusta, seguimientos, las denuncias que hiciste y las decisiones de moderación y avisos sobre ti. También incluye tus estadísticas de propietario y tus ajustes de correo con la lista de correos que te enviamos.
- **Corregirlos:** edita tu perfil en Ajustes y tus proyectos en sus páginas.
- **Eliminarlos:** Ajustes → «Eliminar cuenta». Esto elimina de inmediato tu perfil, tu foto y tu portada y todos tus proyectos, me gusta y seguimientos, y no se puede deshacer. Tu nombre de usuario queda libre.
- **Comunidad:** «Descargar mis datos» también incluye tus hilos, respuestas, las direcciones de tus imágenes, tus votos y tus avisos de respuestas. Eliminar tu cuenta elimina tus imágenes de la comunidad, tus votos, tus avisos y tus hilos sin respuestas de otras personas; el resto de tus publicaciones se queda sin tu nombre, tu foto ni tu enlace. Las imágenes de la comunidad están en las copias de seguridad diarias, como las demás subidas (14 días).
- **Oponerte o reclamar:** escribe a [{{ legal_contact_email }}](mailto:{{ legal_contact_email }}). Si vives en la UE, el Reino Unido o Ucrania, también puedes reclamar ante tu autoridad de protección de datos.

## Cookies {#cookies}

Usamos solo las cookies que el sitio necesita para funcionar. Consulta la [política de cookies](/legal/cookies/).

## Cambios {#changes}

Si esta política cambia, actualizamos la fecha de arriba. Si el cambio es importante, te pediremos que aceptes los Términos actualizados en tu próxima visita.
