# Como e onde treinar uma LoRA do Projeto

Passo a passo para transformar os seus desenhos numa LoRA e usar no **BiazziTech AI Studio**.
Tudo aqui é de graça: o treino roda na GPU gratuita do Google Colab (ou do Kaggle), e o seu PC só prepara as imagens.

![Caminho de uma LoRA: do desenho ao Studio](img/01-fluxo.svg)

---

## 1. Antes de começar: SD 1.5 ou SDXL?

Uma LoRA **só funciona no mesmo tipo de modelo em que foi treinada**. Decida primeiro onde você vai gerar as imagens:

![SD 1.5 no PC ou SDXL pela ponte do Colab](img/03-escolha.svg)

| | **SD 1.5** | **SDXL** |
|---|---|---|
| Onde gera | SD local do Studio (Vulkan), no seu PC | GPU do Colab, ligada no Studio pela ponte |
| Resolução do preparo | `--resolution 512` | `--resolution 1024` (padrão) |
| Modelo base do treino | o mesmo SD 1.5 que você usa para gerar (o Studio instala o `stable-diffusion-v1-5`) | `cagliostrolab/animagine-xl-3.1` ou `OnomaAIResearch/Illustrious-xl-early-release-v0` |
| Precisa de internet para gerar | não | sim |
| Qualidade do traço anos 90/2000 | boa | melhor |

> **Dica:** dá para treinar as duas a partir do mesmo dataset. Prepare duas vezes (512 e 1024) com nomes de gatilho diferentes.

---

## 2. Onde treinar

| Opção | Custo | Prós | Contras |
|---|---|---|---|
| **Google Colab** (recomendado) | grátis | já integrado: lê e grava direto no seu Google Drive; notebook pronto | a GPU T4 nem sempre está disponível; a sessão cai se ficar ociosa ou passar do tempo permitido |
| **Kaggle** | grátis | cota semanal de GPU (cerca de 30 h), costuma ser mais estável que o Colab | precisa verificar a conta por telefone para liberar GPU e internet; não lê o seu Drive (você sobe os arquivos) |
| **Seu PC (GPU NVIDIA CUDA, 8–16+ GB VRAM)** | grátis | tudo offline e sem limite de sessão | exige placa NVIDIA com CUDA (`requirements-train.txt` + PyTorch CUDA); GPUs de 4 GB (como a T400) ou sem CUDA (AMD/Intel/Vulkan) não aguentam o treino |
| **Seu PC (sem CUDA / GPU 4 GB)** | — | — | **não serve para treinar**: o PC só prepara as imagens e gera com a LoRA pronta (SD 1.5 no SD local via Vulkan) |
| **Pagas** (Civitai, RunPod e parecidos) | pago por uso | GPU forte na hora, sem fila | custam dinheiro; no Civitai, o dataset fica na plataforma deles |

> **CUDA vs. Vulkan / SD local:**
> - **Para treinar (`train_lora.py`):** é obrigatório usar **GPU NVIDIA com CUDA** (localmente no seu PC ou na nuvem pelo **Google Colab / Kaggle T4**). O script para se não detectar CUDA.
> - **Para gerar imagens (SD local / Vulkan):** o `stable-diffusion.cpp` do BiazziTech AI Studio roda em **Vulkan** (funciona até em GPUs simples/integradas), mas serve **apenas para inferência (gerar imagens)** — ele não treina LoRAs. Treine a LoRA SD 1.5 em CUDA (Colab/Kaggle ou PC NVIDIA) e depois use o `.safetensors` pronto no SD local (Vulkan).

Os limites do Colab e do Kaggle mudam com o tempo. Se o Colab disser que não há GPU, tente mais tarde ou use o Kaggle (seção 6).

---

## 3. Preparar o dataset no seu PC

### 3.1 Colocar o projeto dentro do Google Drive

O notebook procura o projeto em `Meu Drive/lora_my_style`. Com o Google Drive para computador instalado, clone o repositório dentro dele:

```powershell
cd "H:\Meu Drive"
git clone https://github.com/faustobiazzi/lora_my_style.git
```

Tudo que você fizer em `datasets/processed` aparece sozinho no Colab, e o que o Colab salvar volta para o PC.

### 3.2 Separar as imagens

| Tipo de LoRA | Quantas imagens | O que juntar |
|---|---|---|
| **Estilo** (o seu traço) | 20 a 40 | páginas, quadros e ilustrações variadas: personagens, ângulos e cenários diferentes |
| **Personagem** (um rosto/visual) | 15 a 30 | o mesmo personagem em poses, roupas, expressões e fundos diferentes (model sheets ajudam) |

- **Escaneie a 300 dpi.** A 150 dpi os quadros saem com uns 500 px e são **ignorados** no preparo de 1024 (precisariam ser ampliados mais de 2x). Se só tiver scans pequenos, prepare com `--resolution 512`.
- Evite páginas com muito texto, balões cheios ou marcas d'água.
- Nomeie arquivos ou pastas com o nome dos personagens (`Alex vs Sam.jpg`, `Lutas/Alex_estudo.jpg`). O preparo usa as **Fichas de Personagem do Studio** para descrever quem está na cena.

### 3.3 Rodar o preparador

Na pasta do projeto, rode o `.bat`. Na primeira vez ele cria um ambiente Python leve em `%LOCALAPPDATA%\BiazziTech\lora_meggido_venv` (fora do Google Drive, para não sincronizar milhares de arquivos na nuvem nem dar conflito entre PCs diferentes).

**LoRA de estilo, a partir de páginas escaneadas** (fatia os quadros e limpa o papel):

```bat
bat\Preparar_Dataset_Local.bat --input "D:\Desenhos\Projeto\Paginas" --output datasets\processed --trigger my_style --mode style --extract-panels --clean-lineart
```

**LoRA de personagem, a partir de model sheets** (separa cada pose):

```bat
bat\Preparar_Dataset_Local.bat --input "D:\Desenhos\Projeto\Model Sheets" --output datasets\processed --trigger Alex_my_style --mode character --split-sheets
```

**Para SD 1.5**, acrescente `--resolution 512` (e use outro gatilho, ex.: `my_style_sd15`).

O resultado fica em `datasets\processed\<gatilho>\`: uma `.png` e uma `.txt` (legenda) para cada imagem, mais um `.zip` com tudo. Exemplo real da ferramenta com uma página de teste:

![Página escaneada virando 4 quadros recortados e limpos](img/02-recorte-e-limpeza.png)

Legenda gerada para o primeiro quadro (o arquivo se chamava `Alex_luta_pagina1.jpg` e havia uma ficha "Alex Silva" no Studio):

```text
my_style, young man, glasses, spiky light hair, black jacket
```

O preparo avisa no final quais recortes foram ignorados (pequenos ou compridos demais) e por quê.

### 3.4 Revisar as legendas

Abra algumas `.txt` e corrija o que estiver errado. A regra é:

- **Estilo:** a legenda descreve **quem** e **o quê** está na imagem (personagens, ação, cenário), mas **não o estilo**. O estilo é o que o gatilho (`my_style`) vai aprender.
- **Personagem:** a legenda tem o gatilho e **o que muda** de uma imagem para outra: pose, roupa, expressão, fundo. Não descreva o que é fixo (rosto, cabelo, cicatriz); isso é o que o gatilho vai aprender.

Exemplo para personagem: `Alex_my_style, sitting, smiling, school uniform, classroom background`.

---

## 4. Treinar no Google Colab

1. Espere o Drive terminar de sincronizar a pasta `datasets\processed`.
2. No navegador, abra o [Google Drive](https://drive.google.com), entre em `lora_my_style/notebooks` e abra **`Treinar_LoRA_Colab.ipynb`** com o **Google Colaboratory**.
3. No menu **Ambiente de execução → Alterar o tipo de ambiente de execução**, escolha **GPU T4** e salve.
4. Rode a **célula 1**. Ela pede permissão para acessar o seu Drive; aceite com a sua conta. Depois instala as bibliotecas (uns minutos).
5. Na **célula 3**, ajuste:
    - `TRIGGER`: o mesmo gatilho usado no preparo (é o nome da pasta em `datasets/processed`);
    - `BASE_MODEL`: Animagine/Illustrious para **SDXL**, ou `stable-diffusion-v1-5/stable-diffusion-v1-5` para **SD 1.5**;
    - `--rank 32` para estilo, `--rank 16` para personagem.

    Rode a célula e acompanhe o `loss médio` de cada época.

6. A **célula 4** gera uma imagem de teste (detecta sozinha se o modelo é **SDXL** ou **SD 1.5**).

O treino salva em `output/`:

- `my_style_ep04.safetensors`, `my_style_ep08.safetensors`: versões intermediárias;
- `my_style.safetensors`: a versão final.

Guarde todas: se a final ficar "exagerada", uma intermediária costuma ser a melhor. Com umas 30 imagens, conte de 20 a 40 minutos no total para SDXL (a maior parte é o download do modelo base), e menos para SD 1.5.

> Se o Colab desconectar no meio, as versões intermediárias já salvas continuam no Drive.

---

## 5. Usar a LoRA no Studio

### SD 1.5, no SD local (no seu PC, offline)

1. Copie o `.safetensors` de `datasets/processed\output\` para `%USERPROFILE%\.biazzitech\sdlocal\models\loras\` (pode criar subpastas, ex.: `estilos\`).
2. No Studio, aba **Imagens**, escolha o gerador **SD local** e um modelo SD 1.5.
3. Clique em **LoRAs**, marque a sua e ajuste o peso: comece em **0.7** (faixa útil: 0.6 a 0.9).
4. Escreva o prompt **com o gatilho**: `my_style, 1boy, black jacket, rain, city at night`.

### LoRA de personagem na ficha

Na ficha do personagem (**👤 Fichas de personagem**), preencha:

- **LoRA do personagem:** o nome do arquivo (ex.: `Alex_my_style`);
- **palavra de ativação:** o gatilho (ex.: `Alex_my_style`).

Assim, sempre que o personagem estiver marcado (ou for reconhecido pelo auxiliar de prompt) e o gerador for o SD local ou um SD de outro PC, o Studio liga a LoRA e coloca o gatilho no prompt sozinho.

### SDXL, pela ponte do Colab

1. Com o notebook aberto e a LoRA treinada, rode a **célula 5**.
2. Ela mostra uma **CHAVE** (nova a cada execução) e, depois, um endereço `https://….trycloudflare.com`.
3. No Studio: **Provedores → + Provedor personalizado**:
    - **Endereço:** a URL do trycloudflare;
    - **Chave:** a CHAVE mostrada;
    - **Usar para:** Imagens.
4. Na aba **Imagens**, escolha esse provedor. As suas LoRAs da pasta `output` aparecem em **LoRAs**.

A ponte só funciona enquanto o notebook estiver aberto. Quando o Colab fechar, o provedor fica fora do ar até você rodar a célula 5 de novo (e a chave muda).

---

## 6. Alternativa: treinar no Kaggle

Use quando o Colab estiver sem GPU.

1. Crie uma conta em [kaggle.com](https://www.kaggle.com) e verifique o telefone (**Settings → Phone verification**), senão a GPU e a internet ficam bloqueadas.
2. Suba dois **Datasets** (**Create → New Dataset**), ambos privados:
    - o **código**: baixe o repositório do GitHub como `.zip` (**Code → Download ZIP**) e suba;
    - o **dataset**: suba o `.zip` que o preparo gerou (`datasets\processed\dataset_<gatilho>.zip`).
3. Crie um **Notebook**, em **Settings** ligue **Accelerator: GPU T4** e **Internet: on**, e adicione os dois datasets (**Add Input**).
4. Numa célula, rode (troque os nomes das pastas pelos que aparecem em `/kaggle/input`):

        !cp -r /kaggle/input/lora-my_style-codigo/lora_my_style-main /kaggle/working/lora_my_style
        %cd /kaggle/working/lora_my_style
        !pip install -q -r requirements-train.txt
        !python train_lora.py --dataset /kaggle/input/my_style-90s-dataset/my_style \
            --base-model cagliostrolab/animagine-xl-3.1 --output-dir /kaggle/working/output \
            --output-name my_style --rank 32 --alpha 16 --epochs 12

5. No fim, baixe os `.safetensors` pela aba **Output** do notebook e siga a seção 5.

---

## 7. Problemas comuns

| Sintoma | O que fazer |
|---|---|
| Colab: "não é possível conectar ao back-end da GPU" | a cota grátis acabou por hoje; tente mais tarde ou use o Kaggle |
| `CUDA out of memory` no treino | use `--rank 16`; feche outras sessões do Colab |
| Muitas imagens "ignoradas" no preparo | os scans estão pequenos: reescaneie a 300 dpi ou prepare com `--resolution 512` |
| A LoRA "não pega" (imagem igual sem ela) | confira se o gatilho está no prompt e se o tipo bate (SD 1.5 com SD 1.5, SDXL com SDXL); suba o peso para 0.9–1.0; treine mais épocas ou com mais imagens |
| A LoRA "exagera" (imagens borradas, sempre a mesma pose) | use uma versão intermediária (`_ep08`, `_ep04`) ou baixe o peso para 0.5–0.6 |
| O personagem sai sempre com a mesma roupa ou fundo | as legendas não descreveram o que muda; revise as `.txt` (seção 3.4) e treine de novo |
| O Drive tinha uma pasta `.venv` antiga sincronizando muitos arquivos | o `.bat` agora cria o ambiente em `%LOCALAPPDATA%\BiazziTech\lora_meggido_venv`; se existir uma `.venv` antiga dentro da pasta do Drive, pode apagá-la |
| O Studio não lista a LoRA da ponte | o notebook fechou ou a URL/chave mudou: rode a célula 5 de novo e atualize o provedor |
