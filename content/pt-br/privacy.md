# Política de privacidade

Última atualização em 21 de novembro de 2026.

Tradução por conveniência; a versão em inglês prevalece.

Esta página explica o que o {{ site_name }} guarda sobre você, por quê, por quanto tempo e o que você pode fazer a respeito. Ela descreve o que o site realmente faz.

## Quem é o responsável {#controller}

Operador do {{ site_name }} e controlador dos seus dados: **{{ legal_operator_name }}**.
Dúvidas ou solicitações: [{{ legal_contact_email }}](mailto:{{ legal_contact_email }}).

## O que guardamos e por quê {#data}

**Quando você entra com o GitHub.** O GitHub nos envia:

- o id da sua conta, seu login, nome, bio, link do avatar e os outros campos públicos do seu perfil do GitHub;
- os endereços de e-mail da sua conta do GitHub.

Pedimos ao GitHub só duas permissões: `read:user` e `user:email`. Pela sua conta, nunca temos acesso aos seus repositórios, nem privados nem públicos. Não guardamos seu token de acesso do GitHub depois do login. Precisamos desses dados para criar sua conta e reconhecer você da próxima vez (execução do nosso acordo com você). Seu login do GitHub é atualizado a cada entrada, então seu perfil sempre leva à sua conta atual do GitHub.

**Seu perfil.** Nome de usuário, nome de exibição, resumo curto, “Sobre”, localização, um status (por exemplo, “Aberto a trabalho”), até 10 habilidades, até 6 links, projetos fixados e seu idioma. Tudo, exceto o nome de usuário, é opcional. O nome de exibição e o “Sobre” começam com seu nome e sua bio do GitHub; você pode mudá-los ou removê-los em Configurações. Também guardamos o endereço da sua imagem do GitHub, só para que “Usar minha imagem do GitHub” possa copiá-la; ela nunca é exibida. Seu nome de usuário, nome de exibição, resumo curto, “Sobre”, localização, status, habilidades, links, projetos fixados, login do GitHub e o mês em que você entrou são **públicos**.

**Foto de perfil e capa.** Você pode enviar uma foto e uma imagem de capa larga, ou copiar uma vez sua imagem do GitHub. Cada imagem é recodificada (a foto em 512×512, a capa em 1500×500), o que remove metadados ocultos como a localização GPS, recebe um nome de arquivo aleatório e é guardada em nosso armazenamento: as páginas nunca carregam sua foto do GitHub. As duas são **públicas**. Quando você remove ou substitui uma delas, ou exclui sua conta, o arquivo é apagado; cópias ficam nos backups por até 14 dias. Sem foto, mostramos suas iniciais.

**Seu endereço de e-mail.** É guardado com a sua conta e visível apenas para a nossa equipe. Nunca aparece no site. Enquanto as notificações por e-mail estiverem desligadas no site, o único e-mail que ele envia é um aviso para a nossa equipe sobre uma mensagem ao suporte. Quando estiverem ligadas, enviamos para este endereço (ou para outro que você confirmar em Configurações → Notificações) os e-mails descritos abaixo em “E-mails nossos”. Também o usamos para falar com você sobre a sua conta, uma denúncia ou uma mensagem ao suporte.

**Seus projetos.** Tudo o que você preenche: nome, slogan, descrição, links, tags, as ferramentas de IA que você diz ter usado (exibidas como declaradas pelo autor), capturas de tela e entradas do diário de desenvolvimento. Projetos publicados são públicos; rascunhos só são visíveis para você e para a nossa equipe. As capturas de tela são recodificadas no envio, o que remove metadados ocultos, como dados da câmera ou localização por GPS.

Você pode publicar como criou seu projeto: o problema que ele resolve, como usou IA, o que foi mais difícil e o tempo de desenvolvimento. Indicamos que essas informações foram declaradas por você. Armazenamos o total de commits na branch padrão e a data da verificação para mostrar a proporção associada à sua conta do GitHub. Quando a equipe destaca um projeto, registramos a seleção e a data. Armazenamos em cache imagens para compartilhamento criadas a partir de dados públicos do projeto e do perfil. Removemos esses arquivos ao excluir o projeto ou a conta.

**Verificações de comprovação.** Para conceder selos, verificamos os fatos nós mesmos (nosso interesse legítimo em mostrar comprovações confiáveis):

- *Repo owner:* consultamos a API pública do GitHub sobre o repositório que você vincula e o verificamos de novo toda semana. A lista de outros colaboradores do GitHub é lida durante a verificação e não é guardada. Guardamos:
    - o id dele, o id da conta do dono, se ele é seu, a data de criação e o campo Website;
    - o primeiro commit do histórico (id e data);
    - o número dos seus commits, as datas do seu primeiro e último commit e o número de semanas com commits seus;
    - o estado de uma revisão manual, quando ela é necessária;
    - se o arquivo de verificação foi encontrado, quando você o usa em um repositório de organização.
- *Domain verified:* consultamos os registros DNS do domínio do seu projeto ou acessamos a página dele para encontrar seu token de verificação.
- *Steady:* acessamos o endereço do seu projeto a cada poucas horas e guardamos se ele respondeu e com que rapidez. Essas verificações ficam guardadas por **90 dias**.

Os resultados aparecem na página pública do seu projeto.

**Quem você segue e curtidas.** Guardamos quem você segue e quais projetos você curtiu. Os outros veem apenas os totais, não as listas.

**Denúncias e moderação.**

- Se você denunciar um projeto, um perfil ou uma entrada do diário de desenvolvimento, guardamos o motivo e os detalhes que você escrever.
- As denúncias são vistas pelos moderadores (pessoas com o badge de moderador) e pela equipe. Para decidir, eles também veem o conteúdo denunciado e o histórico da pessoa denunciada no {{ site_name }}: quando ela entrou, sanções anteriores, outras denúncias sobre ela e projetos removidos. As páginas de moderação não mostram endereços de e-mail.
- A pessoa denunciada nunca fica sabendo quem a denunciou.
- Quando os moderadores agem, guardamos a decisão e o motivo. Um projeto removido mantém o conteúdo e o motivo (só você, os moderadores e a equipe veem). Os campos do perfil limpos (foto e capa, título e “Sobre”, ou links) são apagados. Silenciamentos e banimentos são guardados com motivo, início e fim.
- Você vê o motivo em um aviso no site, que guardamos até você excluir sua conta. As decisões sobre você e esses avisos estão em “Baixar meus dados”.
- Para recorrer de uma decisão, escreva para [{{ contact_email }}](mailto:{{ contact_email }}).

**Comunidade.** Quando você publica na comunidade, guardamos:

- seus tópicos: seção, título, texto, datas e se um tópico foi editado, fixado, trancado ou removido;
- suas respostas: texto e a qual publicação elas respondem;
- as imagens que você anexa. Elas são recodificadas como as capturas de tela: metadados ocultos, como a localização GPS, são removidos, os nomes dos arquivos são aleatórios e guardamos uma cópia de até 1600 px e uma miniatura de 640 px em nosso armazenamento.

As publicações, suas imagens, o número de votos e seu nome de usuário nelas são **públicos**. Também guardamos seus votos; ninguém vê quem votou em quê, nem no site nem na administração.

Quando você exclui uma publicação, o texto e as imagens são apagados na hora. O título de um tópico fica enquanto houver respostas de outras pessoas embaixo dele, mostrado como “[excluído]”. Quando os moderadores removem uma publicação, as imagens são apagadas na hora e o texto é guardado com o motivo, visível só para você, os moderadores e a equipe. Os moderadores veem as publicações denunciadas junto com o histórico do autor, como nas outras denúncias.

**Avisos de respostas.** Quando alguém responde ao seu tópico ou à sua resposta, guardamos um aviso para você (qual resposta, quando e quando você abriu a lista), além do horário do aviso não lido mais recente, para que o menu possa mostrar uma marca. Só você os vê. Eles são excluídos depois de **90 dias** ou junto com a sua conta. Nunca os enviamos por e-mail.

**Evasão de banimento.** Quando uma conta é banida, guardamos um hash de mão única, com sal, do id de usuário do GitHub (nunca o id em si), com o motivo e a data de fim. Ele serve apenas para reconhecer a mesma conta do GitHub se ela se cadastrar de novo durante o banimento. É apagado quando o banimento termina ou é revogado, também se a conta banida tiver sido excluída nesse meio-tempo.

**Aceite dos Termos.** Guardamos qual versão dos Termos você aceitou e quando.

**Registro de auditoria.** Mantemos um registro interno de mudanças de selos, ações de moderação e exclusões de contas, para que as decisões possam ser conferidas depois. Só a nossa equipe pode vê-lo.

**Registros do aplicativo.** Os registros do nosso aplicativo contêm o método da solicitação, uma rota com dados ocultos, o status, tamanho e duração da resposta e erros sanitizados. Não contêm endereços IP, dados do navegador, nomes de usuário, parâmetros de consulta nem conteúdo de formulários.

**Registro de erros.** Quando algo falha, o aplicativo grava uma entrada curta em um arquivo de erros no nosso servidor. A entrada contém:

- a hora e um número de referência aleatório (o que aparece na página de erro);
- o método da requisição e o endereço da página sem o que vem depois de `?`, com os nomes de usuário trocados por `[user]`;
- o status da resposta e a parte do código que falhou;
- a mensagem técnica de erro, sem endereços de e-mail, endereços IP e qualquer coisa que pareça uma senha ou chave.

Páginas não encontradas vão para um arquivo separado, cada endereço no máximo uma vez por minuto. Esses arquivos nunca contêm seu endereço IP, dados do navegador, cookies, o que você digitou em um formulário, seu e-mail ou seu nome de usuário. Cada arquivo é limitado a 5 MB mais 5 cópias anteriores; ao atingir o limite, a mais antiga é apagada.

Os registros de roteamento do nosso provedor de hospedagem web incluem os endereços IP dos visitantes. Esses registros e os registros JSON de stdout do aplicativo são mantidos no fluxo de registros do provedor por até aproximadamente uma semana. Somente o titular da conta de hospedagem pode ler esse fluxo. Os registros do aplicativo não incluem endereços IP nem dados pessoais. No lançamento, não usamos arquivo de registros de longo prazo nem complemento de registros, e nosso provedor de DNS não atua como proxy do tráfego do site. Atualizamos esta política antes de adicionar um arquivo de registros ou ativar um proxy de tráfego.

**Proteção contra abusos.** Para limitar abusos, contamos algumas ações (por exemplo, curtidas por hora) no banco de dados do site. Cada contador é um número ligado à sua conta ou a um projeto, sem endereço IP, e vale por no máximo 24 horas. Depois disso deixa de ser usado, mas a linha pode ficar no banco até ser limpa. Uma exceção: quando você busca pessoas sem estar conectado, o contador fica ligado por 10 minutos a um hash unidirecional com sal do seu endereço IP (nunca ao próprio endereço). O que você busca nunca é guardado.

**Publicidade e rastreamento.** Não usamos publicidade nem scripts de rastreamento de terceiros. As fontes são servidas pelo nosso servidor.

**Backups.** Todos os dias fazemos uma cópia do banco de dados e das imagens enviadas (capturas de tela, fotos de perfil e capas) e guardamos cada cópia por 14 dias. Se você excluir sua conta, seus dados ficam nesses backups até que o último que os contém seja substituído, no máximo 14 dias depois.
**Informações para contratação.** Você pode adicionar um status profissional, uma especialidade e um endereço de contato ao seu perfil público. Ao informar um status ou uma especialidade, você aparece no diretório de criadores. O endereço de contato só é público se você o informar. Pode ser um e-mail ou um link. Nunca buscamos esse endereço na sua conta do GitHub.

**Histórico de selos.** Guardamos as datas da primeira concessão, da última confirmação e, se for o caso, da perda de cada selo até a exclusão do projeto ou da conta. A aba de evidências do seu perfil público mostra as datas dos selos vigentes de projetos publicados. O histórico está incluído na exportação dos seus dados.

**Estatísticas para o dono.** Para mostrar com que frequência o seu perfil e os seus projetos são vistos, contamos as visualizações do perfil, as visualizações de cada projeto e os cliques em “Visitar o site” e “Entrar em contato”. Guardamos só totais semanais por perfil ou projeto (por exemplo, “34 visualizações do perfil na semana 47”), nunca quem visitou: nenhum endereço IP, dado do navegador, cookie ou id de visitante. Para que uma pessoa conte uma vez por dia, o site mantém no cache até o fim do dia um hash de mão única, com sal, do endereço e do navegador do visitante (ou do id da conta, quando conectado); o sal muda todo dia. Suas próprias visualizações, a equipe, buscadores e outros bots e as prévias de links não são contados. Só você vê os seus números (Configurações → Estatísticas). As visualizações são contadas por um pequeno script depois que a página é exibida; sem JavaScript, só os cliques são contados.

**E-mails nossos.** Só quando as notificações por e-mail estão ligadas no site, e só como você escolher em Configurações → Notificações: status do projeto (um domínio deixa de ser verificado, um site para de responder ou volta a responder, Steady conquistado ou perdido; ligado por padrão), novos seguidores (no máximo um e-mail por dia; desligado por padrão), um resumo semanal dos seus números, da sua sequência, dos seus selos e do que as pessoas que você segue lançaram (desligado por padrão) e novidades do Shipmark (desligado por padrão). Se você informar outro endereço, enviamos a ele um link de confirmação e só o usamos depois que o link for aberto. Todo e-mail tem um link que desliga aquele tipo sem precisar entrar. Os e-mails não têm pixels de rastreamento nem links de redirecionamento, então não sabemos se você os abre. Guardamos um registro de cada e-mail (tipo, endereço, status, horário) e o texto dele por 90 dias, para enviá-lo e tentar de novo se preciso. Se o nosso serviço de e-mail informar que um endereço recusa e-mails de forma permanente ou que um e-mail foi marcado como spam, registramos isso e paramos de escrever para ele. Os links de confirmação expiram em 3 dias e os de cancelamento em 90 dias. Você pode alterar suas preferências a qualquer momento nas configurações.


## Mensagens ao suporte {#support}

Quando você nos escreve pelo [formulário de suporte](/support/), guardamos o tema, o assunto, sua mensagem, o e-mail informado (ou o da sua conta), a conta com que você estava conectado, o número de referência de uma página de erro, se veio de uma, e até 3 anexos. As imagens são recodificadas como as outras (metadados ocultos, como a localização GPS, são removidos); arquivos de texto são guardados como texto. Os anexos ficam em armazenamento privado, sem endereço público: só a equipe com acesso à caixa de suporte pode baixá-los. Usamos seu e-mail apenas para responder.

Não guardamos seu endereço IP nem dados do navegador com a mensagem. Para limitar spam, o cache do servidor contém contadores identificados por um hash unidirecional com salt do seu endereço IP, nunca pelo endereço em si. Em produção, esse cache usa o banco de dados. Um contador se aplica por no máximo 24 horas. As linhas expiradas do cache podem permanecer no banco até serem removidas durante a manutenção diária. O hash não é guardado com a mensagem de suporte nem nos registros do aplicativo.

Quando uma mensagem chega, nosso servidor envia para a caixa da equipe um aviso curto em texto simples com sua mensagem e seu e-mail, pelo nosso provedor de e-mail (veja “Quem mais recebe dados”). A equipe pode adicionar notas internas e definir um status (nova, lida, respondida, encerrada). Lemos todas as mensagens, mas não podemos prometer responder a todas. Mensagens encerradas são excluídas 12 meses depois do envio; as demais ficam até serem encerradas. “Baixar meus dados” inclui as mensagens enviadas com a sua conta, e excluir a conta as apaga, inclusive as enviadas sem login a partir do e-mail da sua conta.

## Por quanto tempo guardamos {#retention}

- Sua conta, perfil, projetos, quem você segue e curtidas: até você excluí-los ou excluir a conta.
- Mensagens ao suporte e anexos: encerradas, 12 meses após o envio; as demais, até serem encerradas; junto com a sua conta.
- Tópicos, respostas e imagens da comunidade: até você excluí-los ou excluir sua conta (o que fica está descrito acima, em “Comunidade”). Votos: até você retirá-los ou excluir sua conta.
- Avisos de respostas: 90 dias.
- Foto de perfil e capa: até você removê-las ou substituí-las, ou excluir sua conta.
- Verificações de disponibilidade: 90 dias.
- Decisões de moderação sobre você (silenciamentos, banimentos, projetos removidos) e avisos: enquanto sua conta existir; são apagados com ela. Denúncias sobre você ficam sem vínculo com a conta, só com o nome mostrado na época.
- Hash do id do GitHub de uma conta banida: só até o banimento terminar ou ser revogado.
- Sessões de login: 2 semanas, ou até você sair da conta.
- Denúncias que você fez: permanecem depois de tratadas. Se você excluir sua conta, ficam sem o seu nome.
- Registro de auditoria: é mantido. As entradas sobre uma conta excluída não contêm o nome de usuário nem o e-mail.
- Contadores de proteção contra abusos: no máximo 24 horas.
- Backups: 14 dias. Uma conta excluída some deles em até 14 dias.
- Arquivos do registro de erros: até encherem (5 MB mais 5 cópias anteriores de 5 MB), depois as entradas mais antigas são apagadas.
- Registros de roteamento da hospedagem e stdout do aplicativo: até aproximadamente uma semana no fluxo de registros da hospedagem; sem arquivo de longo prazo no lançamento.
- Estatísticas para o dono: totais semanais por 104 semanas; o hash que conta uma visita por dia, só até o fim daquele dia.
- E-mails enviados a você (tipo, endereço, status, texto): 90 dias. O registro de quais resumos semanais foram enviados: 1 ano.

{{ billing_privacy }}

## Quem mais recebe dados {#recipients}

- **Os provedores de hospedagem web e banco de dados gerenciado** operam o aplicativo e armazenam seus registros para nós.
- **O armazenamento de objetos compatível com S3** guarda imagens enviadas e anexos privados de suporte em nosso nome.
- **O GitHub** fornece o acesso à conta e os dados de perfil e repositórios públicos usados nas verificações. A própria política de privacidade dele se aplica ao seu uso do GitHub.
- **Um provedor de serviço de e-mail** entrega os nossos e-mails: avisos de suporte para a nossa equipe (com a mensagem e o endereço do remetente) e, quando as notificações estão ligadas, e-mails para você (seu endereço e o conteúdo do e-mail). Ele também nos avisa quando um endereço recusa e-mails ou denuncia spam.
- **Os servidores DNS e web do seu projeto** recebem nossas solicitações de verificação. Eles veem o endereço do nosso servidor, não o do visitante.

Não vendemos seus dados nem os compartilhamos para publicidade.

## Seus direitos {#rights}

- **Ver e baixar seus dados:** em Configurações → “Baixar meus dados” você recebe um arquivo JSON com seu perfil (com seus links, habilidades, projetos fixados e os endereços da sua foto e da sua capa), dados do GitHub, projetos, diário de desenvolvimento, curtidas, quem você segue, as denúncias que fez e as decisões de moderação e avisos sobre você. Ele também traz as suas estatísticas de dono e as suas configurações de e-mail, com a lista de e-mails enviados a você.
- **Corrigi-los:** edite seu perfil em Configurações e seus projetos nas páginas deles.
- **Excluí-los:** Configurações → “Excluir conta”. Isso remove na hora seu perfil, sua foto e sua capa e todos os seus projetos, curtidas e quem você segue, e não pode ser desfeito. Seu nome de usuário fica livre.
- **Comunidade:** “Baixar meus dados” também inclui seus tópicos, respostas, os endereços das suas imagens, seus votos e seus avisos de respostas. Excluir sua conta apaga suas imagens da comunidade, seus votos, seus avisos e seus tópicos sem respostas de outras pessoas; as demais publicações ficam sem seu nome, sua foto e seu link. As imagens da comunidade ficam nos backups diários, como os outros envios (14 dias).
- **Se opor ou reclamar:** escreva para [{{ legal_contact_email }}](mailto:{{ legal_contact_email }}). Se você mora na UE, no Reino Unido ou na Ucrânia, também pode reclamar à sua autoridade de proteção de dados.

## Cookies {#cookies}

Usamos apenas os cookies de que o site precisa para funcionar. Veja a [política de cookies](/legal/cookies/).

## Alterações {#changes}

Se esta política mudar, atualizamos a data no topo. Se a mudança for importante, pediremos que você aceite os Termos atualizados na sua próxima visita.
