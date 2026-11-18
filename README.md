# Air Canvas

Desenhe no ar com a mão. O Air Canvas usa a webcam para rastrear sua mão e transforma o gesto de **pinça** (encostar polegar e indicador) em um "clique". O resultado aparece sobre a imagem da câmera, como se você pintasse num vidro à sua frente.

**Funcionalidades:**

- ✏️ Desenhar à mão livre e apagar
- 🪣 Preencher regiões com cor (balde de tinta)
- 📏 Traçar linhas retas
- 🔷 Criar polígonos de 3 a 10 lados, mover, aumentar e girar antes de confirmar
- ↩️ Desfazer e refazer
- 💾 Salvar o desenho em PNG com fundo transparente

---

## Sumário

- [Inicialização](#inicialização)
- [Como funciona](#como-funciona)
- [As ferramentas](#as-ferramentas)
- [Polígonos](#polígonos)
- [Atalhos de teclado](#atalhos-de-teclado)
- [Personalização](#personalização)
- [Estrutura do projeto](#estrutura-do-projeto)

---

## Inicialização

### 1. Pré-requisitos

- **Python 3.9 ou superior** (confira no PyPI se a sua versão é suportada pelo `mediapipe`)
- Uma **webcam**
- **Internet na primeira execução**, para baixar o modelo de rastreamento de mãos (~8 MB)

### 2. Instalação

Dentro da pasta do projeto, crie um ambiente virtual e instale as dependências.

**Windows**
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

**macOS / Linux**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

> O ambiente virtual (`venv`) mantém as bibliotecas do projeto isoladas do resto do seu computador. Sempre que abrir um novo terminal, ative-o de novo antes de rodar.

### 3. Executando

```bash
python main.py
```

Uma janela chamada **Air Canvas** abre mostrando a câmera. Levante a mão: se um esqueleto de linhas brancas aparecer sobre ela, está funcionando.

Para sair, aperte **`Q`** com a janela em foco.

> **Primeira execução:** o programa baixa o arquivo `hand_landmarker.task` para a pasta do projeto. Depois disso, ele não precisa mais de internet.

---

## Como funciona

### O gesto principal: a pinça

| Gesto | O que faz |
|---|---|
| Polegar e indicador **separados** | Move o cursor (sem desenhar) |
| Polegar e indicador **encostados** | **Clique**: desenha, preenche, aciona botões |
| Soltar a pinça | Termina o traço |

- O cursor fica **entre o polegar e o indicador**, mais próximo ao indicador (pode ser ajustado em [Personalização](#personalização)).
- Use sua **mão direita** (também pode ser ajustado em [Personalização](#personalização)).
- A imagem é espelhada, como num espelho: mover a mão para a direita move o cursor para a direita.
- A pinça se ajusta ao tamanho da sua mão, então funciona perto ou longe da câmera.

### A tela

```
┌──────────────────────────────────────────────────────────────┐
│ [CANETA] [BALDE] [POLIG] [BORRACHA] [LINHA] [LIXEIRA]        │  ← ferramentas
├──────────────────────────────────────────────────┬───────────┤
│                                                  │     ●     │
│                                                  │     ●     │
│              ÁREA DE DESENHO                     │     ●     │  ← cores
│                                                  │     ●     │
│                                                  │     ●     │
├──────────────────────────────────────────────────┴───────────┤
│ dicas (aparecem ao usar polígonos)                           │
└──────────────────────────────────────────────────────────────┘
```

- **Escolher uma ferramenta ou cor:** leve o cursor até o botão e faça a pinça.
- Os botões só ativam no **toque** (início da pinça). Se você arrastar com a pinça fechada por cima de um botão, nada acontece. Assim você não troca de ferramenta sem querer enquanto desenha.
- **Desenhar:** só funciona na área livre (abaixo da barra e à esquerda das cores).

---

## As ferramentas

| Ferramenta | Como usar |
|---|---|
| ✏️ **Caneta** | Pince e mova a mão. Solte para terminar o traço. |
| 🪣 **Balde** | Pince **uma vez** dentro de uma região fechada para preenchê-la com a cor atual. |
| 🔷 **Polígono** | Veja a [seção própria](#polígonos). |
| 🧽 **Borracha** | Igual à caneta, mas apaga (traço grosso). Apaga qualquer coisa, inclusive polígonos já confirmados. |
| 📏 **Linha** | Pince no ponto inicial, **segure e mova** (uma prévia acompanha), **solte** no ponto final. |
| 🗑️ **Lixeira** | Limpa toda a tela. Dá para desfazer com `Z`. |

---

## Polígonos

O polígono funciona como no Paint: ele surge editável, você ajusta e depois confirma teclando **ENTER**. Depois de confirmado, não pode mais ser editado.

### Criar

1. Clique em **POLIG** e escolha uma cor.
2. Com a mão **aberta e parada**, mostre na câmera um número de dedos igual ao de lados que quer.
3. Mantenha o cursor parado por **2 segundos**. Aparecem uma prévia e um anel de progresso.
4. Quando o anel fechar, o polígono é criado.

| Para fazer | Mostre |
|---|---|
| Triângulo (3 lados) | 3 dedos |
| Quadrado (4 lados) | 4 dedos |
| Pentágono (5 lados) | 5 dedos |
| Hexágono (6 lados) | 5 dedos numa mão + 1 na outra |
| Até 10 lados | as duas mãos, somando os dedos |

> O mínimo é 3 lados. Se o cursor se mexer demais durante a contagem, ela recomeça.

### Editar

Com o polígono na tela (contorno com realce branco e um ponto no centro):

| Quero | Faça |
|---|---|
| **Mover** | Pince **dentro** do polígono e arraste. Solte para parar. |
| **Aumentar** | Solte a pinça e **afaste** polegar e indicador. |
| **Diminuir** | Aproxime os dois dedos (sem chegar a pinçar). |
| **Girar** | **Gire o pulso** enquanto a mão está aberta. |

**Dica:** a edição de tamanho e rotação "engata" quando você abre bem a mão depois de soltar a pinça. A partir daí, o tamanho e o ângulo atuais são o ponto de partida. Para continuar além do alcance natural da mão, faça uma pinça, abra de novo e prossiga.

### Confirmar ou descartar

| Ação | Resultado |
|---|---|
| Tecla **`ENTER`** | ✅ Confirma (opção mais recomendada, salva exatamente como está)|
| Pinça **fora** do polígono | ✅ Confirma, mas pode alterar o tamanho do polígono |
| Clicar em qualquer ferramenta (inclusive POLIG de novo) | ✅ Confirma, mas também pode influenciar no comportamento do polígono |
| Tecla **`ESC`** | ❌ Descarta |

---

## Atalhos de teclado

Valem com a janela do Air Canvas em foco, em maiúscula ou minúscula.

| Tecla | Ação |
|---|---|
| `Z` | Desfazer |
| `Y` | Refazer |
| `ENTER` | Confirmar o polígono em edição |
| `ESC` | Descartar o polígono em edição |
| `S` | Salvar o desenho em `canvas.png` |
| `H` | Mostrar/ocultar o esqueleto da mão |
| `Q` | Sair |

### Desfazer e refazer

O programa guarda os **últimos 20 estados**. Contam como uma ação: um traço inteiro, uma linha, um polígono confirmado, um preenchimento e limpar a tela.

Se você desfizer algo e **fizer uma nova ação**, o que estava disponível para refazer é descartado.

### Salvando

Aperte **`S`**. O arquivo **`canvas.png`** é gravado na pasta onde você executou o programa.

- O PNG tem **fundo transparente**: só o desenho é salvo, sem a câmera, sem botões e sem a mão.
- Um polígono ainda em edição é confirmado antes de salvar.
- Salvar de novo **sobrescreve** o arquivo. Renomeie o anterior se quiser guardá-lo.

---

## Personalização

Os principais parâmetros estão no topo do `main.py`:

| Parâmetro | O que controla |
|---|---|
| `PREFERRED_HAND` | Mão do cursor (`"Right"` ou `"Left"`) |
| `PEN_THICKNESS` / `ERASER_THICKNESS` | Espessura da caneta e da borracha |
| `OVERLAY_ALPHA` | Opacidade do desenho sobre a câmera (0 a 1) |
| `CURSOR_MIN_CUTOFF` / `CURSOR_BETA` | Suavização do cursor (veja os problemas acima) |
| `POLY_CREATE_HOLD` | Segundos parado para criar um polígono |
| `POLY_SCALE_GAIN` | Sensibilidade do zoom do polígono |
| `POLY_MIN_SIZE` / `POLY_MAX_SIZE` | Tamanho mínimo e máximo do polígono |

E em `hand.py`: `PINCH_ON` e `PINCH_OFF` (sensibilidade da pinça).

> Altere **um parâmetro por vez** e teste. Mantenha `PINCH_ON` menor que `PINCH_OFF`.

Se você versionar o projeto com git, ignore o modelo baixado (ele é regenerado automaticamente):

```
# .gitignore
venv/
hand_landmarker.task
canvas.png
__pycache__/
```

---

## Estrutura do projeto

```
.
├── main.py              # Aplicação: loop principal, gestos, ferramentas e atalhos
├── hand.py              # Rastreamento da mão (MediaPipe): pinça, dedos, ângulo
├── canvas.py            # Superfície de desenho, balde, polígonos, desfazer/refazer
├── ui.py                # Barra de ferramentas, paleta de cores e dicas na tela
├── filters.py           # Suavização do cursor (filtro One Euro)
├── requirements.txt     # Dependências
└── hand_landmarker.task # Modelo de mãos (baixado na primeira execução)
```

**Tecnologias:** [OpenCV](https://opencv.org/) (câmera e desenho), [MediaPipe](https://ai.google.dev/edge/mediapipe) (rastreamento de mãos) e [NumPy](https://numpy.org/) (imagem como matriz).
