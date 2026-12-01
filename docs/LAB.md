# 🖥 LoRA Lab: guia de uso

O LoRA Lab é um painel no navegador para organizar as suas histórias (Projeto, Projeto Exemplo ou qualquer
outra) e fazer LoRAs sem linha de comando. Ele roda no seu PC e só atende o seu PC: ninguém na rede consegue abrir.

- [1. Antes de começar](#1-antes-de-começar)
- [2. Como abrir](#2-como-abrir)
- [3. A tela](#3-a-tela)
- [4. Projetos](#4-projetos)
- [5. 📎 Anexos](#5--anexos)
- [6. 👤 Personagens](#6--personagens)
- [7. 📖 Lore](#7--lore)
- [8. 🗒 Páginas (roteiros)](#8--páginas-roteiros)
- [9. 💬 Assistente](#9--assistente)
- [10. LoRA passo a passo](#10-lora-passo-a-passo)
- [11. Onde fica cada coisa](#11-onde-fica-cada-coisa)
- [12. Configurações opcionais](#12-configurações-opcionais)
- [13. Problemas comuns](#13-problemas-comuns)

---

## 1. Antes de começar

| Precisa | Para quê |
|---|---|
| **Python 3.10 ou mais novo** (o mesmo do AI Studio) | rodar o Lab. Não precisa instalar nada com `pip`: o painel usa só o que vem com o Python. |
| **BiazziTech AI Studio aberto** (`http://localhost:9090`) | só para o **💬 Assistente** e o botão **✨ Prompts por quadro**. Todo o resto funciona com o Studio fechado. |
| **Pasta do AI Studio ao lado** (`projetos pessoais\antigravity-ai-studio`) | para ler anexos **.pdf** e **.docx** (o Lab usa o leitor do Studio). |
| Internet | só para anexar repositórios do GitHub e links, e para instalar o OpenCV na primeira vez que preparar um dataset. |

As fichas de personagem são **as mesmas do AI Studio** (`~/.biazzitech/personagens.json`). Criar, editar ou apagar uma ficha
no Lab muda também no Studio, e vice-versa.

---

## 2. Como abrir

### Jeito mais fácil

1. Abra a pasta `lora_my_style` no Explorador de Arquivos.
2. Entre em `bat` e dê **dois cliques em `Abrir_Lab.bat`**.
3. Uma janela preta abre e o navegador abre sozinho em **http://127.0.0.1:9191**.
4. **Deixe a janela preta aberta** enquanto usa o Lab. Para sair, é só fechá-la.

> Dica: clique com o botão direito em `Abrir_Lab.bat` → **Enviar para → Área de trabalho (criar atalho)**. Assim você abre o Lab
> direto da área de trabalho.

### Pelo terminal

```powershell
cd "C:\caminho\para\lora-lab"
python lab_server.py
```

Outras opções:

```powershell
python lab_server.py --port 9200       # outra porta, se a 9191 estiver ocupada
python lab_server.py --no-browser      # não abre o navegador sozinho
```

### Para usar a IA

Abra também o **AI Studio** (do jeito de sempre). No topo do Lab aparece:

- **● Studio conectado** (verde): o Assistente e os prompts por quadro funcionam.
- **● Studio fechado** (vermelho): abra o Studio e recarregue a página do Lab (F5).

---

## 3. A tela

```
┌──────────────────────────────────────────────────────────────────────┐
│ 🎨 LoRA Lab  ● Studio conectado          [Projetos] [LoRA passo a passo]
├──────────────┬───────────────────────────────────────────────────────┤
│ PROJETOS  +  │ Nome do projeto                 Contexto da IA ▓▓░░░  │
│ ▌Projeto     │ [Visão geral][📎 Anexos][👤][📖 Lore][🗒 Páginas][💬]   │
│  Guerreiros  │                                                       │
│              │   conteúdo da aba escolhida                           │
│ 📂 Pasta     │                                                       │
└──────────────┴───────────────────────────────────────────────────────┘
```

- **No alto, à direita:** dois modos. **Projetos** é para as histórias; **LoRA passo a passo** é para preparar e instalar LoRAs.
- **Na lateral:** a lista de projetos. O Lab lembra o último projeto aberto.
- **Medidor "Contexto da IA":** quanto do material do projeto vai junto em cada pergunta ao Assistente. Se ficar vermelho com
  "Não coube: ...", o material passou do limite (cerca de 90 mil caracteres) e os itens listados ficaram de fora.

---

## 4. Projetos

Um projeto junta tudo de uma história: personagens, lore, roteiros, anexos e a conversa com a IA.

### Criar

1. Na lateral, clique em **+ Novo**.
2. Escreva o **nome** (ex.: `Projeto Exemplo`) e, se quiser, um resumo.
3. Clique em **Criar**.

### Aba "Visão geral"

| Campo | O que colocar |
|---|---|
| **Nome** | o nome do projeto. |
| **Palavra de ativação do estilo (LoRA)** | a palavra da LoRA de estilo deste projeto (ex.: `my_style`). Ela entra nos prompts por quadro e já vem preenchida no passo 1 da LoRA. |
| **Sobre o projeto** | premissa, tom, época, público, referências. A IA lê isso em toda conversa. |
| **Instruções fixas para a IA** | regras que a IA sempre deve seguir. Ex.: *"nunca revele quem é o traidor antes do volume 3"*, *"narração em primeira pessoa"*. |

Botões:

- **Salvar**: grava os campos acima.
- **👁 Ver o contexto que vai para a IA**: mostra o texto exato que o Assistente recebe (descrição, instruções, fichas, lore e
  anexos fixados). Use para conferir se a IA está "sabendo" o que deveria.
- **📂 Abrir pasta**: abre a pasta do projeto no Explorador.
- **Apagar projeto**: apaga lore, roteiros, anexos guardados e conversa. **Não dá para desfazer.** As fichas de personagem
  continuam no Studio.

---

## 5. 📎 Anexos

Anexos são materiais de referência **presos ao projeto**. O Lab lê o texto deles e guarda uma cópia. Os anexos **📌 Fixados**
entram sozinhos no contexto do Assistente.

### Tipos

| Tipo (no menu) | O que colocar no campo | Exemplo |
|---|---|---|
| **Arquivo** | clique em **Escolher arquivos** ou **arraste para a área tracejada** | `roteiro_vol1.md`, `bíblia.pdf`, `fichas.docx`, `mapa.png` |
| **Pasta do PC / Google Drive sincronizado** | o caminho da pasta | `H:\Meu Drive\Projeto\Roteiros` |
| **Repositório do GitHub** | o endereço do repositório, ou de uma subpasta dele | `https://github.com/dono/repo` ou `https://github.com/dono/repo/tree/main/lore` |
| **Link** | o endereço da página | uma wiki, um artigo, um Google Docs compartilhado |

Passo a passo:

1. Abra a aba **📎 Anexos**.
2. Escolha o **tipo** no menu.
3. Preencha o endereço/caminho (ou escolha os arquivos).
4. (Opcional) dê um **nome** para reconhecer depois.
5. Clique em **Anexar**. O Lab lê na hora e mostra quantos caracteres conseguiu ler.

### O que o Lab lê de cada tipo

- **Arquivos:** texto direto de `.md`, `.txt`, `.json`, código (`.py`, `.gd`, `.lua`, `.cs`...). **.pdf** e **.docx** pelo leitor do
  AI Studio. **Imagens** ficam guardadas (dá para baixar de volta), mas não viram texto. Limite: 25 MB por arquivo.
- **Pastas:** a lista de arquivos e o conteúdo de até 60 arquivos de texto. Lê primeiro o `README`, depois `.md` e `.txt`, depois
  o resto. Ignora `.git`, `node_modules`, `.venv` e pastas ocultas.
- **GitHub:** a descrição, a lista de arquivos e o conteúdo dos `.md`/`.txt`/código (até 60 arquivos), começando pelo README.
- **Links:** o texto da página, sem menus nem rodapé. **Google Docs** compartilhado como *"qualquer pessoa com o link"* é
  lido como texto puro.

### Google Drive

**Link de pasta do Drive não funciona** (o Google exige login). Use a pasta sincronizada no PC: escolha **Pasta do PC** e
cole o caminho, por exemplo `H:\Meu Drive\Projeto`. Como o Drive sincroniza, é o mesmo conteúdo.

Documento do **Google Docs** pelo link funciona, se estiver compartilhado como "qualquer pessoa com o link".

### GitHub privado

Repositório privado precisa de um token:

1. No GitHub: **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Dê acesso de leitura (**Contents: Read-only**) só aos repositórios que quiser.
3. Coloque no arquivo `C:\Users\<você>\.env` (o mesmo do AI Studio) uma linha:
   ```
   GITHUB_TOKEN=github_pat_...
   ```
4. Feche e abra o Lab de novo.

### Botões de cada anexo

| Botão | O que faz |
|---|---|
| **📌 Fixado / Solto** | Fixado: entra no contexto da IA. Solto: fica guardado, mas a IA não vê (o anexo fica meio apagado na lista). |
| **👁** | mostra o texto que o Lab leu (é o que a IA recebe). |
| **⬇** | baixa o arquivo de volta (só anexos do tipo Arquivo). |
| **↻** | lê de novo. Use quando a pasta, o repositório ou a página mudar: o Lab **não** atualiza sozinho. |
| **✕** | remove o anexo. Arquivo enviado é apagado do projeto; pasta, repositório e link originais não são mexidos. |

> **Dica:** solte (📌) os anexos grandes que você não está usando no momento. Assim sobra espaço no contexto para o que
> importa e as respostas ficam mais focadas.

---

## 6. 👤 Personagens

As fichas são **as mesmas do AI Studio**. A aba mostra duas listas:

- **Neste projeto:** as fichas que fazem parte desta história. Elas vão para o contexto do Assistente e para os prompts por quadro.
- **Outras fichas do Studio:** todas as outras. Clique em **+ Projeto** para trazer uma para cá, ou em **Tirar do projeto** para
  tirar (a ficha continua existindo).

### Criar ou editar uma ficha

1. Clique em **+ Nova ficha** (ou em **Editar** numa ficha).
2. Preencha:

| Campo | O que colocar |
|---|---|
| **Nome** | nome completo, ex.: `Alex Silva`. |
| **Apelidos** | separados por vírgula, ex.: `Dan, Danny`. O Lab e o Studio reconhecem o personagem por qualquer um deles, e também pelo **primeiro nome** (`Alex`). |
| **Aparência em inglês** | descrição visual para prompts de imagem e legendas de treino. Ex.: `young man, glasses, spiky light hair, black school uniform, neck scar`. |
| **Notas** | personalidade, história, relações. Vai para o Assistente. |
| **Palavra de ativação da LoRA** | se o personagem tem (ou vai ter) LoRA própria, ex.: `Alex_my_style`. |
| **Imagens de referência** | até 4 (PNG, JPG ou WEBP, até 8 MB cada). Clique no ✕ da miniatura para tirar. |

3. Clique em **Salvar ficha**. Ficha nova criada aqui já entra neste projeto.

**Apagar ficha** remove do Studio e de **todos** os projetos. Não dá para desfazer.

---

## 7. 📖 Lore

Páginas de texto para o universo: lugares, facções, linha do tempo, regras de magia, glossário...

### Criar

1. Clique em **+ Nova página**.
2. Escreva o **título** e, se quiser, **etiquetas** separadas por vírgula (ex.: `lugar, norte`).
3. Escreva o texto e clique em **Salvar** (ou **Ctrl+S**).

### Formatação (markdown simples)

| Você escreve | Aparece |
|---|---|
| `# Título`, `## Subtítulo`, `### Seção` | títulos |
| `**negrito**`, `*itálico*` | **negrito**, *itálico* |
| `- item` | lista |
| `> citação` | citação |
| `[[Nome]]` | **link** para outra página de lore, roteiro ou personagem |

### Links `[[ ]]`

- `[[Templo do projeto]]` abre a página de lore com esse título.
- `[[Alex]]` abre a ficha do personagem (vale nome, primeiro nome ou apelido).
- Link **vermelho** = ainda não existe. Clique nele para **criar a página** já com aquele título.

Isso permite escrever a lore "de cima para baixo": escreva `[[Concílio]]` numa página e crie a do Concílio depois, com um clique.

### Achar páginas

O campo **Filtrar...** procura no título e nas etiquetas.

Toda a lore do projeto vai para o contexto do Assistente (até caber; veja o medidor no topo).

---

## 8. 🗒 Páginas (roteiros)

Roteiros de páginas de quadrinho, quadro a quadro. Funciona igual à Lore (criar, editar, etiquetas, `[[links]]`).

### Modelo sugerido

```
tags: capítulo 1

QUADRO 1 — (plano geral) A cidade em chamas vista do alto da torre.
[[Alex]]: Chegamos tarde.

QUADRO 2 — (close) Rosto de Dan, óculos refletindo o fogo.
SFX: CRASH

QUADRO 3 — ...
```

### ✨ Prompts por quadro (precisa do Studio aberto)

1. Abra um roteiro salvo.
2. Clique em **✨ Prompts por quadro**.
3. O Lab manda para o auxiliar de quadrinhos do AI Studio: o texto do roteiro, as **fichas do projeto** (com aparência e imagens)
   e a **palavra de estilo** do projeto.
4. Volta um prompt de imagem por quadro, com a aparência dos personagens repetida igual em todos.
5. Use **Copiar tudo** e cole na aba **Imagens** do Studio, ou clique em **Abrir o Studio**.

Pode levar até alguns minutos, dependendo do provedor de IA que o Studio estiver usando.

---

## 9. 💬 Assistente

Uma conversa com a IA que **já conhece o projeto**. Em cada mensagem vão junto:

1. a descrição e as instruções fixas (Visão geral);
2. as fichas dos personagens do projeto;
3. todas as páginas de lore;
4. os anexos fixados (📌).

Os roteiros **não** vão automaticamente; para falar de um, cole o trecho na pergunta ou cite o título.

Como usar:

1. Abra o AI Studio (o chip no topo do Lab precisa estar verde).
2. Escreva a pergunta e clique em **Enviar** (ou **Ctrl+Enter**).
3. Embaixo de cada resposta aparece qual modelo respondeu (o Studio escolhe pelo rodízio de provedores).

Exemplos do que pedir:

- *"Resuma a linha do tempo até o volume 2 e aponte contradições."*
- *"Escreva o roteiro da página 12, 5 quadros, Alex encontra o Concílio."*
- *"Com base no README do repositório anexado, quais mecânicas do jogo ainda não têm lore?"*
- *"Sugira 10 nomes para a ordem herege, no mesmo tom dos nomes que já existem."*

A conversa fica guardada no projeto (as últimas 60 mensagens; as 20 mais recentes vão para a IA). **Limpar** apaga a conversa,
mas não mexe em lore nem anexos.

> Se a IA "inventar" algo que contradiz a lore, confira em **👁 Ver o contexto** se a página ou o anexo entrou (pode ter ficado de
> fora pelo limite, ou o anexo pode estar solto).

---

## 10. LoRA passo a passo

Clique em **LoRA passo a passo** no topo. São quatro etapas; clique no número para ir direto a qualquer uma.

### Passo 1 · Dataset

Transforma os seus desenhos em imagens de treino com legenda.

| Campo | O que colocar |
|---|---|
| **Pasta com os desenhos** | a pasta com as páginas escaneadas ou os model sheets, ex.: `D:\Desenhos\Projeto\Paginas` (subpastas também são lidas). |
| **Tipo de LoRA** | **Estilo**: aprende o seu traço. **Personagem**: aprende rosto, cabelo, roupa de uma ficha. |
| **Palavra de ativação** | a palavra que vai "ligar" a LoRA nos prompts. Estilo: a do projeto (`my_style`). Personagem: a da ficha (`Alex_my_style`). |
| **Ficha do personagem** | (só no tipo Personagem) qual ficha. |
| **Tamanho** | **1024** para SDXL (Animagine, Illustrious; melhor qualidade, treina no Colab). **512** para SD 1.5 (roda no SD local do Studio em PC simples). |
| **Fatiar páginas em quadros** | corta cada página em quadros, sem a moldura. Bom para estilo. |
| **Separar poses do model sheet** | separa cada pose de uma folha de model sheet. Bom para personagem. |
| **Limpar papel/grafite do escaneado** | deixa o fundo branco e o traço preto firme. |
| **Tags extras fixas** | palavras que entram em todas as legendas, ex.: `monochrome, screentone`. |

Ao trocar o tipo, o Lab já marca as opções mais comuns (estilo: fatiar quadros; personagem: separar poses).

Clique em **Preparar dataset**. O andamento aparece embaixo:

- **Na primeira vez**, o Lab cria o ambiente Python em `%LOCALAPPDATA%\BiazziTech\lora_meggido_venv` e instala OpenCV,
  Pillow e numpy (alguns minutos, precisa de internet). É o mesmo ambiente do `bat\Preparar_Dataset_Local.bat`, fora do
  Google Drive. Nas próximas vezes é rápido.
- No fim aparece quantas imagens ficaram prontas, quantas foram ignoradas (pequenas ou compridas demais) e o `.zip`.
- **Parar** interrompe.

**Dica de nomes:** o preparo reconhece personagens pelo **nome do arquivo ou da pasta**. Um arquivo `Alex vs Sam p01.png`
recebe na legenda a aparência das fichas do Alex e do Sam. Na LoRA de estilo, isso ajuda a palavra de ativação a aprender só o
traço, e não os rostos.

Resultado: `datasets\processed\<palavra>\` (imagens `.png` + legendas `.txt`) e `datasets\processed\dataset_<palavra>.zip`.

### Passo 2 · Legendas

1. Escolha o **Dataset** no menu.
2. Cada imagem aparece com a legenda embaixo. Corrija o que precisar e clique em **Salvar** naquela imagem.
3. **Tirar do dataset** apaga a imagem e a legenda (use para quadros ruins: só texto, muito escuros, cortados errado).

Regra de ouro das legendas:

- **LoRA de estilo:** descreva o que **não é** o seu traço (quem aparece, o que está acontecendo, o cenário). O que não for
  descrito, a palavra de ativação aprende, e você quer que ela aprenda só o estilo.
- **LoRA de personagem:** descreva o que **muda** de uma imagem para outra (pose, roupa, expressão, fundo). Não descreva o que é
  fixo do personagem (rosto, cabelo, cicatriz): isso a palavra de ativação deve aprender.

### Passo 3 · Treinar

O treino é feito de graça no **Google Colab** (GPU T4). O passo 3 mostra o roteiro e os valores:

1. Espere a pasta `datasets/processed/<palavra>` subir para o Google Drive (`datasets/processed`).
2. Abra `notebooks/Treinar_LoRA_Colab.ipynb` pelo Google Drive no navegador e escolha **GPU T4** em
   *Ambiente de execução → Alterar o tipo de ambiente de execução*.
3. No Lab, escolha o **Dataset** e o **Modelo base**, e clique em **Copiar valores**.
4. Cole na **célula 3** do notebook (no lugar de `TRIGGER = ...` e `BASE_MODEL = ...`). O Lab sugere o *rank*: 32 para estilo, 16
   para personagem.
5. Rode as células **1**, **3** e **4**.
6. Em 15 a 20 minutos, o `output/<palavra>.safetensors` desce sozinho para o PC pelo Drive.

Sem GPU no Colab? Use o **Kaggle** (botão **Abrir o Kaggle**). Os detalhes estão em [TREINAR.md](TREINAR.md).

### Passo 4 · Usar

Lista as LoRAs que estão em `output\`. Para cada uma:

1. (Opcional) escolha uma **ficha** no menu. Ela passa a usar essa LoRA no Studio.
2. Confira a **palavra de ativação** e o **peso** (0.8 é um bom começo; suba para 0.9–1.0 se "não pegar", desça para 0.5–0.6 se
   "exagerar").
3. Clique em **Instalar**. O Lab:
   - copia o `.safetensors` para o SD local do Studio (`~/.biazzitech/sdlocal/models/loras`);
   - se escolheu uma ficha, grava nela o arquivo, a palavra de ativação e o peso.
4. No AI Studio, aba **Imagens**, a LoRA já aparece.

Lembre: **LoRA SDXL só funciona em modelo SDXL; LoRA SD 1.5 só em SD 1.5.**

Botões **📂 output** e **📂 LoRAs do SD local** abrem as pastas.

---

## 11. Onde fica cada coisa

| O quê | Onde |
|---|---|
| Projetos (lore, roteiros, anexos, conversa) | `lora_my_style\projetos\<projeto>\` (fica **fora do Git**) |
| ├ dados do projeto e lista de anexos | `projeto.json` |
| ├ arquivos enviados | `anexos\` |
| ├ texto lido de cada anexo | `cache\` |
| ├ páginas de lore | `lore\<página>.md` |
| ├ roteiros | `paginas\<roteiro>.md` |
| └ conversa do Assistente | `conversa.json` |
| Fichas de personagem | `~/.biazzitech/personagens.json` e `~/.biazzitech/personagens/` (as do AI Studio) |
| Datasets preparados | `lora_my_style\datasets\processed\` |
| LoRAs treinadas | `lora_my_style\output\` |
| LoRAs instaladas no SD local | `~/.biazzitech/sdlocal/models/loras\` |
| Ambiente Python do preparo | `%LOCALAPPDATA%\BiazziTech\lora_meggido_venv` |

Lore e roteiros são arquivos `.md` comuns: dá para abrir e editar em qualquer editor, e eles aparecem no Lab ao recarregar a
página. Como a pasta `lora_my_style` fica no Drive, os projetos também ficam com backup na nuvem.

> **Backup:** a pasta `projetos\` não vai para o GitHub (é pessoal). Se quiser versionar a lore no Git, tire a linha
> `projetos/` do `.gitignore`.

---

## 12. Configurações opcionais

Variáveis de ambiente (defina antes de abrir, ou coloque no `.bat`):

| Variável | Padrão | Para quê |
|---|---|---|
| `MEGGIDO_LAB_PORT` | `9191` | porta do painel |
| `MEGGIDO_LAB_HOME` | `lora_my_style\projetos` | outra pasta para os projetos |
| `STUDIO_URL` | `http://127.0.0.1:9090` | endereço do AI Studio (se você mudou a porta dele) |
| `STUDIO_TOKEN` | — | se o Studio estiver pedindo login também no próprio PC |
| `STUDIO_DIR` | a pasta `antigravity-ai-studio` ao lado | onde está o AI Studio (para ler .pdf/.docx) |
| `GITHUB_TOKEN` | — | repositórios privados (pode ficar no `~/.env`) |
| `MEGGIDO_STUDIO_JSON` | `~/.biazzitech/personagens.json` | outro arquivo de fichas |
| `MEGGIDO_VENV` | `%LOCALAPPDATA%\BiazziTech\lora_meggido_venv` | outro lugar para o ambiente Python do preparo |

Exemplo no PowerShell:

```powershell
$env:STUDIO_URL = "http://127.0.0.1:8080"; python lab_server.py
```

---

## 13. Problemas comuns

| Problema | O que fazer |
|---|---|
| O navegador não abriu | abra à mão: **http://127.0.0.1:9191**. |
| "Address already in use" / porta ocupada | o Lab já está aberto em outra janela; ou use `python lab_server.py --port 9200`. |
| "O servidor do Lab não respondeu" | a janela preta foi fechada. Abra o `Abrir_Lab.bat` de novo. |
| Chip **● Studio fechado** | abra o AI Studio e aperte F5 no Lab. Se o Studio usa outra porta, defina `STUDIO_URL`. |
| "O Studio pediu login" | no Studio, desligue a senha para o próprio PC, ou defina `STUDIO_TOKEN`. |
| Anexo .pdf/.docx diz "deixe o AI Studio na pasta ao lado" | o Lab não achou o Studio. Defina `STUDIO_DIR` com o caminho da pasta do Studio. |
| "Repositório não encontrado" | confira o link; se for privado, configure o `GITHUB_TOKEN` (seção 5). |
| Link do Google Drive não lê | use **Pasta do PC** com a pasta sincronizada (`H:\Meu Drive\...`). |
| "A página não tem texto que dê para ler" | a página precisa de login ou monta o conteúdo com JavaScript. Salve como PDF e anexe como arquivo. |
| Anexo desatualizado | clique em **↻** no anexo. |
| A IA ignora parte da lore | veja o medidor no topo e **👁 Ver o contexto**. Solte (📌) anexos grandes que não precisa agora. |
| Preparo parou na instalação | confira a internet e clique em **Preparar dataset** de novo: ele completa o que faltou. |
| Poucos quadros recortados | desligue **Fatiar páginas em quadros** para páginas sem moldura clara, ou recorte à mão. |
| Muitas imagens "ignoradas" | são pequenas demais (precisariam ampliar mais de 2×) ou compridas demais (mais de 4:1). Escaneie em resolução maior. |
| LoRA instalada não aparece no Studio | recarregue a aba Imagens do Studio; confira se o tipo (SD 1.5 ou SDXL) bate com o modelo escolhido. |
