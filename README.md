# 🎨 LoRA Lab

Laboratório pessoal enxuto para **preparar datasets (Python + OpenCV)**, **auto-etiquetar com as Fichas de Personagem do BiazziTech AI Studio** e **treinar LoRAs SDXL (estilo anime/mangá anos 80–90–00s e personagens)** usando a GPU gratuita do Google Colab / Kaggle — sem consumir espaço do disco `C:`.

---

## Como a arquitetura funciona

1. **Sincronização automática via Google Drive (`datasets/processed`):**
   - Tudo que o OpenCV recorta/limpa localmente em `datasets/processed/` já fica sincronizado no Google Drive (`/content/drive/MyDrive/lora_lab`).
   - Quando o Colab termina o treino em ~15–20 minutos, o arquivo `.safetensors` salvo em `output/` desce automaticamente de volta para o seu PC.
2. **Ponte com as Fichas de Personagem do BiazziTech AI Studio (`~/.biazzitech/personagens.json`):**
   - **Modo Estilo (`--mode style`):** reconhece nomes/apelidos dos personagens no nome do arquivo/pasta (ex.: `Lucas vs Sam.jpg`) e injeta a descrição física em inglês (`look`) no `.txt`, removendo termos de estilo — assim a *trigger word* (`my_style`) absorve **somente o seu traço/arte-final**.
   - **Modo Personagem (`--mode character`):** gera `.txt` enxutos com a *trigger word* do personagem (ex.: `Alex_my_style`), forçando o modelo a memorizar o rosto, óculos, cabelo e cicatrizes.
3. **Receitas Clássicas Anos 80–90–00s (`meggido_lora/presets_90s.py`):**
   - Presets prontos para **Animagine XL 3.1** e **Illustrious XL** inspirados em *Dragon Ball Z (Cell/Boo)*, *Saint Seiya: Hades*, *Evangelion*, *Fullmetal Alchemist*, *Full Metal Panic!*, *Hellsing*, *Samurai X*, *Peacemaker Kurogane* e *Naruto clássico*, com filtro negativo anti-plástico moderno.
4. **Ponte reversa para o BiazziTech AI Studio (`colab_sd_bridge.py`):**
   - Expõe a API `/sdapi/v1` no Colab para você conectar a GPU T4 + suas LoRAs recém-treinadas direto na aba **Imagens** do `http://localhost:9090`.

---

## 🖥 LoRA Lab (painel)

Painel local, no mesmo visual do AI Studio, para organizar as histórias e fazer as LoRAs sem linha de comando.
Só precisa de Python (biblioteca padrão).

**Para abrir:** dois cliques em `bat\Abrir_Lab.bat` (ou `python lab_server.py`). O navegador abre em http://127.0.0.1:9191;
deixe a janela preta aberta enquanto usa. Para o Assistente e os prompts por quadro, deixe o AI Studio aberto também.

> 📗 **Guia completo, passo a passo de cada parte:** [docs/LAB.md](docs/LAB.md)

- **Projetos** (Projeto, Projeto Exemplo, qualquer outro), cada um com:
  - **📎 Anexos fixos**: arquivos enviados (.md, .txt, .pdf, .docx, imagens, código), **pastas do PC** (inclusive a do Google Drive sincronizado, ex.: `H:\Meu Drive\...`), **repositórios do GitHub** (README e .md/.txt, também de uma subpasta: `.../tree/main/lore`) e **links** (páginas e Google Docs público). 📌 Fixado = entra no contexto da IA; ↻ lê de novo.
  - **👤 Personagens**: as mesmas fichas do AI Studio (`personagens.json`); o projeto só marca quais fazem parte dele.
  - **📖 Lore**: páginas em markdown com etiquetas e links `[[Nome]]` (para outra página ou para uma ficha; link vermelho cria a página).
  - **🗒 Páginas**: roteiros quadro a quadro; **✨ Prompts por quadro** manda o roteiro e as fichas do projeto para o auxiliar de quadrinhos do Studio.
  - **💬 Assistente**: conversa que já recebe descrição, instruções fixas, fichas, lore e anexos fixados (o medidor no topo mostra quanto cabe).
- **LoRA passo a passo**: 1) preparar o dataset (usa o mesmo ambiente Python do `.bat`, em `%LOCALAPPDATA%\BiazziTech\lora_meggido_venv`), 2) revisar as legendas ao lado de cada imagem, 3) valores para a célula do Colab, 4) instalar a `.safetensors` no SD local do Studio e ligar à ficha.

A IA vem do **AI Studio** aberto (rodízio de provedores e chaves dele). Sem o Studio, o resto do painel funciona.
Os projetos ficam em `projetos/` (fora do Git). Variáveis opcionais: `MEGGIDO_LAB_PORT`, `MEGGIDO_LAB_HOME`,
`STUDIO_URL` (padrão `http://127.0.0.1:9090`), `STUDIO_TOKEN` (se o Studio pedir login), `STUDIO_DIR` (para ler .pdf/.docx
com o extrator do Studio; por padrão a pasta `antigravity-ai-studio` ao lado) e `GITHUB_TOKEN` (repositórios privados; pode ficar no `~/.env`).
O painel só atende este PC (127.0.0.1).

---

## Uso rápido

> 📘 **Passo a passo completo, com imagens:** [docs/TREINAR.md](docs/TREINAR.md) (também em [PDF](docs/TREINAR.pdf)) — onde treinar (Colab, Kaggle), como preparar as imagens e como usar a LoRA no Studio.

### 1. Preparar recortes e legendas no PC
O script `bat\Preparar_Dataset_Local.bat` cria o ambiente Python leve em `%LOCALAPPDATA%\BiazziTech\lora_meggido_venv` (`--no-cache-dir`, fora do Google Drive para não sincronizar milhares de arquivos nem conflitar entre PCs):

```bat
REM 1) Fatiar páginas escaneadas em quadros e limpar o papel sulfite para LoRA de Estilo:
bat\Preparar_Dataset_Local.bat --input "D:\Desenhos\Projeto\Paginas" --output datasets\processed --trigger my_style --mode style --extract-panels --clean-lineart

REM 2) Separar poses de um Model Sheet para LoRA de Personagem:
bat\Preparar_Dataset_Local.bat --input "D:\Desenhos\Projeto\Model Sheets" --output datasets\processed --trigger Alex_my_style --mode character --split-sheets
```

### 2. Treinar gratuitamente no Google Colab
1. Abra `notebooks/Treinar_LoRA_Colab.ipynb` direto pelo seu Google Drive no navegador (com **GPU T4** ativada).
2. Execute as células 1, 3 e 4.
3. O arquivo `output/my_style.safetensors` aparecerá automaticamente em `datasets/processed\output\`.

### 3. Usar a LoRA no Studio
Uma LoRA só funciona no mesmo tipo de modelo em que foi treinada:

| Treino | Onde usar | Como |
|---|---|---|
| **SD 1.5** (`--resolution 512` no preparo, `BASE_MODEL` = um modelo anime de SD 1.5) | SD local do Studio (Vulkan), PC simples | copie o `.safetensors` para `~/.biazzitech/sdlocal/models/loras` e escolha a LoRA na aba **Imagens** |
| **SDXL** (Animagine / Illustrious, 1024) | Ponte do Colab (célula 5) ou SD local com SDXL | no PC simples a SDXL fica lenta (minutos por imagem numa GPU de 4 GB); prefira a ponte |

O arquivo sai no formato **kohya** (`lora_unet_*`), que o stable-diffusion.cpp do Studio, o AUTOMATIC1111/Forge e o diffusers carregam.

Imagens pequenas demais (precisariam ser ampliadas mais de 2x) ou compridas demais (mais de 4:1) são ignoradas no preparo e no treino, e o preparo lista quais foram. Nada é esticado: a proporção é mantida.

### 4. Rodar os testes locais
```powershell
python -m unittest discover -s tests -v
```
