# Cómo funciona la verificación

Un proyecto puede conseguir tres sellos. Cada uno es un hecho que comprobamos nosotros y volvemos a comprobar, nunca algo que el autor escribe.

Los sellos se calculan a partir de las últimas comprobaciones cada vez que se muestra una página, así que un sello que ya no se cumple simplemente desaparece. Ninguno dice quién escribió el código.

## Repo owner {#authored}

**Qué significa:** el repositorio público de GitHub vinculado al proyecto pertenece a la cuenta personal de GitHub de quien lo publicó, o contiene el archivo de verificación de este proyecto, que solo puede añadir alguien con permiso de escritura. Habla del repositorio, no de quién escribió el código.

**Cómo conseguirlo:**

1. En la página de edición del proyecto, escribe el repositorio como `owner/name` y guarda.
2. Pulsa «Comprobar repositorio». Consultamos la API pública de GitHub.
3. Si el repositorio pertenece a tu cuenta personal de GitHub y no es un fork, aparece el sello.
4. Repositorio de una organización o un equipo: copia el token del proyecto en «¿Repositorio de una organización o un equipo?», añade en la raíz de la rama principal un archivo `.shipmark-verify` que contenga solo ese token y vuelve a pulsar «Comprobar repositorio».

Comparamos cuentas y repositorios por los identificadores numéricos de GitHub, no por los nombres: cambiar el nombre no cambia nada, y un repositorio borrado que se vuelve a crear con el mismo nombre es otro repositorio. Solo leemos datos públicos.

**Qué más registramos:** cuándo se creó el repositorio, su primer commit, cuántos commits vienen de tu cuenta y cuándo se hicieron el primero y el último, y en cuántas semanas tus commits cambiaron código (los bots no cuentan). La página del proyecto muestra estos datos en «Qué se comprobó». Las fechas de los commits las escribe quien hace el commit, así que describen la historia, pero no la demuestran.

**Cómo se vuelve a comprobar:** cada semana volvemos a buscar el repositorio por su identificador.

## Domain verified {#live}

**Qué significa:** el autor controla el dominio en el que funciona el proyecto.

**Cómo conseguirlo:**

1. Añade la dirección del sitio en la página de edición del proyecto y guarda. La página mostrará un token creado para este proyecto y este dominio.
2. Muestra el token de una de estas dos formas:
   - un registro TXT en el DNS del dominio (sirve para cualquier sitio), o
   - una etiqueta meta dentro de `<head>` de la página de inicio, que debe abrirse públicamente (sin iniciar sesión), responder 200 OK en menos de 5 segundos y pesar menos de 512 KB.
3. Pulsa «Verificar ahora». Los cambios de DNS pueden tardar unos minutos y a veces hasta una hora.
4. No quites el registro ni la etiqueta después: se vuelven a comprobar.

`www.example.com` y `example.com` cuentan como el mismo dominio. La dirección base de un servicio de alojamiento compartido por muchos sitios (como `github.io` o `vercel.app`) no se puede verificar; tu propia dirección en él (`yourname.github.io`), sí.

**Cómo se vuelve a comprobar:** una vez al día comprobamos todos los dominios que no se hayan confirmado en los últimos 30 días. El sello solo vale mientras el dominio se haya confirmado en los últimos 35 días.

## Steady {#steady}

**Qué significa:** el proyecto sigue en línea, no solo el día del lanzamiento.

**Cómo conseguirlo:** no tienes que hacer nada. Mientras un proyecto tenga Domain verified, consultamos su dirección aproximadamente cada 3 horas. Una comprobación es correcta si el sitio responde con un estado HTTP inferior a 400 en menos de 5 segundos y desde el dominio verificado (una respuesta que llega solo tras redirigir a otro dominio no cuenta). El sello se consigue cuando, en los últimos 30 días:

- hubo al menos 40 comprobaciones, y
- al menos el 95 % de ellas fueron correctas.

La página del proyecto muestra el porcentaje de disponibilidad y una franja de 30 días. Guardamos los resultados 90 días.

## Cuando una comprobación falla {#when-checks-fail}

Un sello desaparece en cuanto su hecho deja de ser cierto y vuelve cuando la comprobación pasa de nuevo. Cada vez que se consigue o se retira Repo owner o Domain verified, el cambio queda en nuestro registro interno.

- **Repo owner** se retira si el repositorio se borra, se hace privado o se transfiere a otra cuenta, pasa a ser un fork, falta el archivo de verificación o el autor vincula otro repositorio. Si GitHub no responde, no cambia nada y la siguiente ejecución lo intenta de nuevo.
- **Domain verified** se retira al momento si el token ya no está en el DNS ni en la página de inicio. Si el sitio o su DNS no responden, lo intentamos en la siguiente ejecución; tras 35 días sin confirmación, el sello desaparece. Cambiar la dirección del proyecto a otro dominio empieza de cero.
- **Steady** se retira cuando la disponibilidad de los últimos 30 días baja del 95 % o el proyecto pierde Domain verified. Una caída breve no lo quita.

Un «Verificar ahora» manual que falla nunca retira un sello: quizá solo estás probando el otro método.

## Cómo evitamos las trampas {#anti-gaming}

- Un dominio solo puede verificarse para un proyecto a la vez, y un repositorio solo puede vincularse a un proyecto.
- Los tokens son aleatorios, se crean para un proyecto y un dominio y nunca se reutilizan.
- Los forks nunca cuentan, por ningún camino hacia Repo owner.
- Repo owner espera una breve revisión manual en tres casos: el primer commit es mucho más antiguo que el repositorio, el mismo primer commit pertenece a un repositorio vinculado a otro proyecto de aquí, o GitHub no muestra commits de tu cuenta.
- Las comprobaciones tienen límite: hasta 5 comprobaciones de dominio cada 10 minutos y el mismo repositorio una vez cada 10 minutos.
- Cualquiera puede denunciar un proyecto que crea copiado o engañoso. Los moderadores revisan las denuncias y pueden ocultar proyectos.

## Qué es declarado por el autor {#self-declared}

Estas partes de un proyecto las escribe el autor y **no** las comprobamos. La página las marca como «declarado por el autor»:

- «Creado con»: las herramientas de IA que el autor dice haber usado;
- el tiempo de desarrollo y la historia de cómo se hizo;
- nombre, lema, descripción, capturas de pantalla, etiquetas y fecha de lanzamiento.

## Qué no podemos comprobar {#limits}

{{ site_name }} comprueba hechos que puede demostrar: a quién pertenece el repositorio de GitHub vinculado, quién controla el dominio y si el sitio responde. No comprueba ni puede comprobar quién escribió el código, cuánta IA se usó ni la calidad o la seguridad de un producto. El dueño del repositorio puede cambiar el historial y las fechas de los commits. Si crees que un proyecto está copiado, denúncialo.

## Insignias junto a un nombre {#badges}

Las insignias describen el papel de una persona en {{ site_name }}, no sus proyectos. Las otorgan los administradores del sitio y muestran cuándo se otorgaron.

- **Cuenta oficial:** la gestiona el equipo de {{ site_name }}, por ejemplo la cuenta que publica noticias. No tiene permisos especiales en el sitio.
- **Moderador:** una persona que ayuda a moderar {{ site_name }}. Los moderadores revisan denuncias y pueden retirar contenido o limitar cuentas dentro de límites fijos, siempre con un motivo que la persona ve.

Toca o haz clic en una insignia para ver qué significa y desde cuándo la tiene esa persona. Las insignias no se pueden comprar ni solicitar.
