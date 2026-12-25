# Algoritmo de Triagem de Arquivos

Aplicativo desktop em Python que organiza arquivos automaticamente de acordo com o tipo. Ele monitora uma pasta, detecta cada arquivo novo, padroniza o nome, move o arquivo para o diretório correspondente à sua extensão e registra a operação em um histórico armazenado em um banco de dados SQLite.

Pastas como Downloads acumulam arquivos de tipos variados com nomes inconsistentes. A Triagem de Arquivos executa essa organização de forma contínua e sem intervenção do usuário.

## Regras de organização

A separação é feita pelo tipo do arquivo:

| Extensões | Destino |
|---|---|
| `.pdf`, `.docx`, `.txt` | Destino PDFs/Docs |
| `.jpg`, `.jpeg`, `.png`, `.gif` | Destino Imagens |
| Qualquer outra | Destino Geral |

## Histórico

O histórico é um banco de dados **SQLite** (SQL), salvo no arquivo `historico de monitoramento.db`, que é criado automaticamente na pasta de execução do programa:

- A tabela `historico` guarda uma linha por arquivo movido: data e hora, nome original, novo nome, pasta de destino e caminho completo do arquivo no destino
- A aba **Histórico / DB** do aplicativo exibe as 50 movimentações mais recentes
- O arquivo também pode ser aberto em qualquer cliente SQLite, como o DB Browser for SQLite, e consultado com SQL, por exemplo: `SELECT * FROM historico ORDER BY id DESC;`

## Funcionalidades

- Monitoramento de uma pasta em tempo real
- Aguarda a conclusão do download antes de processar o arquivo e ignora temporários como `.crdownload`, `.part`, `.tmp` e `.aria2`
- Padronização de nomes: espaços são substituídos por `_` e, opcionalmente, a data é adicionada ao início (`20261211_foto_praia_01.jpg`)
- Separação por tipo em até três pastas de destino
- Prevenção de sobrescrita: se o nome já existir no destino, é criado `nome_(1).ext`, `nome_(2).ext` e assim por diante
- Histórico de todas as movimentações, com data e hora, nome original, novo nome e pasta de destino
- Validação dos diretórios antes de iniciar, com notificação na tela quando algum caminho não é informado ou a pasta monitorada não existe

## Como usar

**Requisitos:** Python 3.9 ou superior. O projeto foi desenvolvido no Windows.

```bash
pip install customtkinter watchdog
python Codigo.py
```

1. Na aba **Diretórios**, informe as quatro pastas: a pasta monitorada e os destinos de PDFs/Docs, Imagens e Geral.
2. Marque ou desmarque a opção **Adicionar data no prefixo**.
3. Na aba **Monitoramento**, clique em **Iniciar monitoramento**.
4. Acompanhe o log em tempo real e consulte as movimentações anteriores na aba **Histórico / DB**.

## Como funciona

1. A biblioteca **watchdog** observa a pasta monitorada e dispara eventos de criação e de renomeação de arquivos. O evento de renomeação é necessário porque os navegadores gravam o download como `.crdownload` e renomeiam o arquivo ao concluir.
2. Arquivos temporários são ignorados. Para os demais, o programa aguarda o tamanho do arquivo parar de variar, o que indica que o download terminou.
3. O nome é padronizado com expressões regulares e o destino é definido pela extensão.
4. O arquivo é movido com `shutil`. Se já existir um arquivo com o mesmo nome no destino, é acrescentado um sufixo numérico.
5. A operação é registrada na tabela `historico` do **SQLite**, criado automaticamente na primeira execução, e passa a aparecer no log e na aba Histórico / DB.

Ao iniciar, o programa também processa os arquivos que já estavam na pasta monitorada. O monitoramento roda em uma thread separada e envia as mensagens para a interface por meio de uma fila (`queue`).

## O que este projeto demonstra

- Programação orientada a eventos, com o padrão Observer do watchdog
- Armazenamento de dados com SQLite (criação de tabela, inserção e consulta)
- Interface com CustomTkinter
- Manipulação de arquivos com `pathlib`, `shutil` e expressões regulares
- Tratamento de erros e logging, de modo que a falha em um arquivo não interrompa o monitoramento

## Estrutura

```
.
├── Codigo.py                       # aplicação completa: interface, monitor e banco
├── historico de monitoramento.db   # criado automaticamente na primeira execução
├── PDFs e Docs/                    # PDF, Word (.docx) e texto (.txt)
├── Imagens/                        # PNG, JPEG (.jpg, .jpeg) e GIF
└── Geral/                          # qualquer outro tipo de arquivo
```

As pastas de destino (PDFs e Docs, Imagens e Geral) são escolhidas na aba **Diretórios** e podem ficar em qualquer local do computador. Os nomes acima são apenas um exemplo.

## Uso prático

As capturas de tela abaixo mostram o aplicativo em funcionamento, desde a tela inicial até a consulta do histórico.

### 1. Tela inicial: monitoramento parado

É a aba **Monitoramento** antes de o programa começar a observar a pasta. No topo ficam as três abas do aplicativo (**Monitoramento**, **Diretórios** e **Histórico / DB**), com a aba ativa destacada em verde. Abaixo delas há o quadro **Ação**, com o botão **Iniciar monitoramento**, e o quadro **Estado**, que exibe **Status: parado** em laranja. A área escura na parte inferior é o log, ainda vazio.

![Aba Monitoramento com o status parado](images/01-Status_parado.png)

### 2. Configuração dos diretórios

Na aba **Diretórios** são informadas as quatro pastas usadas pelo programa: **Pasta Monitorada**, **Destino PDFs/Docs**, **Destino Imagens** e **Destino Geral**. Cada uma tem um campo com o caminho escolhido e um botão **Procurar** para selecionar a pasta. No exemplo, a pasta monitorada é `Pasta/Downloads` e os destinos são `Pasta/Relatorios`, `Pasta/Imagens` e `Pasta/geral`.

![Aba Diretórios com as quatro pastas preenchidas](images/02-Pastas.jpeg)

### 3. Alerta de diretórios não informados

Quando há uma tentativa de iniciar o monitoramento sem os caminhos preenchidos, o programa exibe o aviso **Diretórios não informados** no canto superior direito. A notificação lista os campos que precisam ser preenchidos e pode ser fechada no botão **×**. Os campos pendentes da aba **Diretórios** ficam contornados em vermelho.

![Alerta de diretórios não informados e campos destacados em vermelho](images/03-alerta.png)

### 4. Monitoramento em andamento

Com o monitoramento ativo, o botão passa a ser **Parar monitoramento**, em vermelho, e o quadro **Estado** exibe **Status: monitorando**, em azul. O log mostra uma linha para cada arquivo organizado, com um marcador verde, o horário e o novo nome. No exemplo, foram processados uma imagem (`.png`), um documento (`.docx`) e uma apresentação (`.pptx`), todos com a data no início do nome.

![Aba Monitoramento com o status monitorando e o log de arquivos organizados](images/04-status_monitorado.png)

### 5. Histórico das movimentações

A aba **Histórico / DB** apresenta os registros salvos no banco de dados, do mais recente para o mais antigo. O botão **Atualizar histórico** recarrega a lista. A tabela tem três colunas:

- **Data e hora:** momento em que o arquivo foi movido.
- **Arquivo:** nome original e, abaixo, o novo nome (**renomeado para**).
- **Realocação:** pasta de destino do arquivo.

No último registro visível, o sufixo `_(2)` mostra a prevenção de sobrescrita para nomes que já existem no destino. A barra de rolagem à direita permite ver os demais registros.

![Aba Histórico / DB com a tabela de movimentações](images/05-Historico.jpeg)
