# Como funciona a comprovação

Um projeto pode conquistar três selos. Cada um é um fato que nós mesmos verificamos e verificamos de novo, nunca algo que o autor escreve.

Os selos são calculados a partir das verificações mais recentes toda vez que uma página é exibida, então um selo que deixou de valer simplesmente desaparece. Nenhum deles diz quem escreveu o código.

## Repo owner {#authored}

**O que significa:** o repositório público do GitHub vinculado ao projeto pertence à conta pessoal do GitHub de quem o publicou, ou contém o arquivo de verificação deste projeto, que só alguém com permissão de escrita consegue adicionar. Fala do repositório, não de quem escreveu o código.

**Como conquistar:**

1. Na página de edição do projeto, informe o repositório no formato `owner/name` e salve.
2. Clique em “Verificar repositório”. Consultamos a API pública do GitHub.
3. Se o repositório pertencer à sua conta pessoal do GitHub e não for um fork, o selo aparece.
4. Repositório de uma organização ou equipe: copie o token do projeto em “Repositório de uma organização ou equipe?”, adicione na raiz do branch padrão um arquivo `.shipmark-verify` contendo só esse token e clique em “Verificar repositório” de novo.

Comparamos contas e repositórios pelos IDs numéricos do GitHub, não pelos nomes: renomear não muda nada, e um repositório apagado e recriado com o mesmo nome é outro repositório. Lemos apenas dados públicos.

**O que mais registramos:** quando o repositório foi criado, seu primeiro commit, quantos commits vêm da sua conta e quando foram o primeiro e o último, e em quantas semanas seus commits alteraram código (bots não contam). A página do projeto mostra esses fatos em “O que foi verificado”. As datas dos commits são escritas por quem faz o commit, então descrevem o histórico, mas não o comprovam.

**Como é verificado de novo:** toda semana buscamos o repositório outra vez pelo ID.

## Domain verified {#live}

**O que significa:** o autor controla o domínio em que o projeto roda.

**Como conquistar:**

1. Adicione o endereço do site na página de edição do projeto e salve. A página mostra então um token criado para este projeto e este domínio.
2. Mostre o token de uma destas duas formas:
   - um registro TXT no DNS do domínio (funciona para qualquer site), ou
   - uma meta tag dentro do `<head>` da página inicial, que precisa abrir publicamente (sem login), responder 200 OK em até 5 segundos e ter menos de 512 KB.
3. Clique em “Verificar agora”. Mudanças de DNS podem aparecer em alguns minutos, às vezes em até uma hora.
4. Mantenha o registro ou a tag depois: eles são verificados de novo.

`www.example.com` e `example.com` contam como o mesmo domínio. O endereço base de um serviço de hospedagem compartilhado por muitos sites (como `github.io` ou `vercel.app`) não pode ser verificado; o seu próprio endereço nele (`yourname.github.io`) pode.

**Como é verificado de novo:** uma vez por dia verificamos todos os domínios que não foram confirmados nos últimos 30 dias. O selo só vale enquanto o domínio tiver sido confirmado nos últimos 35 dias.

## Steady {#steady}

**O que significa:** o projeto continua no ar, não só no dia do lançamento.

**Como conquistar:** não há nada a fazer. Enquanto um projeto tiver Domain verified, acessamos o endereço dele mais ou menos a cada 3 horas. Uma verificação dá certo quando o site responde com status HTTP abaixo de 400 em até 5 segundos, a partir do domínio verificado (uma resposta que só chega depois de redirecionar para outro domínio não conta). O selo é conquistado quando, nos últimos 30 dias:

- houve pelo menos 40 verificações, e
- pelo menos 95% delas deram certo.

A página do projeto mostra a porcentagem de disponibilidade e uma faixa de 30 dias. Os resultados ficam guardados por 90 dias.

## Quando uma verificação falha {#when-checks-fail}

Um selo sai assim que o fato deixa de ser verdade e volta quando a verificação passa de novo. Cada vez que Repo owner ou Domain verified é conquistado ou retirado, a mudança fica registrada no nosso log interno.

- **Repo owner** é retirado se o repositório for apagado, tornado privado ou transferido para outra conta, virar um fork, se o arquivo de verificação sumir ou se o autor vincular outro repositório. Se o GitHub não responder, nada muda e a próxima execução tenta de novo.
- **Domain verified** é retirado na hora se o token não estiver mais no DNS nem na página inicial. Se o site ou o DNS dele não responder, tentamos de novo na próxima execução; depois de 35 dias sem confirmação, o selo sai. Trocar o endereço do projeto para outro domínio começa tudo do zero.
- **Steady** é retirado quando a disponibilidade dos últimos 30 dias fica abaixo de 95% ou o projeto perde Domain verified. Uma queda curta não o tira.

Um “Verificar agora” manual que falha nunca retira um selo: talvez você só esteja tentando o outro método.

## Como evitamos trapaças {#anti-gaming}

- Um domínio só pode ser verificado para um projeto por vez, e um repositório só pode ser vinculado a um projeto.
- Os tokens são aleatórios, criados para um projeto e um domínio, e nunca reutilizados.
- Forks nunca contam, em nenhum caminho até Repo owner.
- Repo owner aguarda uma breve revisão manual em três casos: o primeiro commit é muito mais antigo que o repositório, o mesmo primeiro commit pertence a um repositório vinculado a outro projeto aqui, ou o GitHub não mostra commits da sua conta.
- As verificações têm limite: até 5 verificações de domínio a cada 10 minutos, e o mesmo repositório uma vez a cada 10 minutos.
- Qualquer pessoa pode denunciar um projeto que pareça copiado ou enganoso. Os moderadores analisam as denúncias e podem ocultar projetos.

## O que é declarado pelo autor {#self-declared}

Estas partes de um projeto são escritas pelo autor e **não** são verificadas por nós. A página as marca como “declarado pelo autor”:

- “Feito com”: as ferramentas de IA que o autor diz ter usado;
- o tempo de desenvolvimento e a história de como o projeto foi feito;
- nome, slogan, descrição, capturas de tela, tags e data de lançamento.

## O que não podemos verificar {#limits}

O {{ site_name }} verifica fatos que consegue comprovar: a quem pertence o repositório do GitHub vinculado, quem controla o domínio e se o site responde. Ele não verifica nem consegue verificar quem escreveu o código, quanto de IA foi usado, nem a qualidade ou a segurança de um produto. O dono do repositório pode alterar o histórico e as datas dos commits. Se você acha que um projeto foi copiado, denuncie.

## Badges ao lado de um nome {#badges}

Os badges descrevem o papel de uma pessoa no {{ site_name }}, não os projetos dela. Eles são concedidos pelos administradores do site e mostram quando foram concedidos.

- **Conta oficial:** mantida pela equipe do {{ site_name }}, por exemplo a conta que publica as novidades. Não tem nenhum direito especial no site.
- **Moderador:** uma pessoa que ajuda a moderar o {{ site_name }}. Os moderadores analisam denúncias e podem remover conteúdo ou limitar contas dentro de limites fixos, sempre com um motivo que a pessoa vê.

Toque ou clique em um badge para ver o que ele significa e desde quando a pessoa o tem. Badges não podem ser comprados nem pedidos.
