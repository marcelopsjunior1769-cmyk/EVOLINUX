# Etapa 10 — diagnósticos integrados ao EvoLinux 0.5.1

O aplicativo agora cruza os arquivos ALSA/USB e reconstrói o teste registrado
com `pw-dump -m`. As funções estão na aba existente **Identificar saídas • offline**,
na seção **4 • Mixer e teste registrado**. Não há reprodução ou escrita no hardware.

## Abrir e conferir

Depois de baixar `evolinux-fontes.tar.gz` para `~/Downloads`, extraia o pacote:

```bash
tar -xzf "$HOME/Downloads/evolinux-fontes.tar.gz" -C "$HOME/Documentos/CODEX"
cd "$HOME/Documentos/CODEX/EVOLINUX-0.5.1"
PYTHONPATH=src python3 -m evolinux --simulate
```

O arquivo contém uma pasta própria `EVOLINUX-0.5.1`; o projeto anterior
`EVOLINUX` não é substituído por esses comandos. Se já existir uma pasta
`EVOLINUX-0.5.1` com alterações suas, extraia em outro diretório vazio.
Requer Python 3.10+, Tkinter (`python3-tk` no Ubuntu) e sessão gráfica.
Não é necessário instalar o pacote Python para executar pelos fontes.

Abra **Identificar saídas • offline → 4 • Mixer e teste registrado** e clique
em **Abrir exemplos enviados**. Confira os controles internos, as ligações e
as pendências nas três seções. A importação só lê arquivos locais.

O modo existente `--real` continua disponível para leitura ALSA/PipeWire;
as informações importadas permanecem históricas também nesse modo. Uma captura
importada nunca estabelece que a EVO esteja conectada agora.

## O que os arquivos fornecidos demonstram

| Evidência | Resultado observado | Limite |
| --- | --- | --- |
| Identidade USB | `2708:000a` no usbmixer e nos descritores | A saída de amixer não contém VID/PID; associação depende da procedência |
| Unidade USB 60 | 24 controles ALSA, índices 0–23, seis valores cada | Índices não identificam conectores |
| Unidade USB 61 | 24 controles ALSA, índices 24–47, quatro valores cada | Não permite associar automaticamente os fones |
| Valores | 48 controles com todos os valores ALSA em zero | Zero é o mínimo anunciado pelo driver, −127 dB; não é medição do ganho físico |
| Clock | Fonte interna selecionada; validade interna indicada | Leitura histórica, sem prova de simultaneidade com o teste |
| Registro PipeWire | 24 links ativos AUX0…AUX23 correspondentes à EVO no bloco 6 de 57 | Links não são amostras de áudio nem prova de sinal no jack |
| Player | ID 209 no registro; destino exato da EVO | IDs são descobertos, não fixados no código |
| Formato negociado no trecho | Sink S24LE, player S32LE, ambos 48 kHz e 24 canais | `EnumFormat` não substitui `Format`; não é medição de clock físico |
| Outras fontes | Três links do Ardour chegando à EVO | Link ativo não informa se havia áudio nessa fonte |
| Master do Ardour | Ligado à saída analógica interna do computador | É um caminho separado do teste AUX0 |

O nome `Analogue 5 Volume` não significa que os 48 controles ajustem apenas
o conector 5. O programa cruza nome e índice com unidade, controle e quantidade
de posições do usbmixer. A escala aceita nesta versão é explicitamente a dos
arquivos fornecidos: ALSA 0…127, valor bruto USB −32512…0 e escala do driver
−127…0 dB. Valores acima do mínimo não recebem ganho físico presumido.

A hipótese de atenuação interna merece investigação, mas esses arquivos não
comprovam que ela causou a ausência de indicação na mesa. Também não demonstram
que os controles anunciados atuem como esperado no firmware.

Os descritores contêm `Couldn't open device` e `Junk at end of descriptor`.
Há mais de uma configuração descrita; a listagem não estabelece qual estava
ativa. A extensão 50 anuncia 34 canais, enquanto o ALSA expõe 24 controles
por unidade de mixer. Essa diferença não é resolvida inventando um mapa.
`ctlerr=0` é uma política de tratamento de erros do driver, não uma contagem.

## Importação e estados

O parser de eventos aceita uma sequência de arrays JSON, mescla atualizações
parciais e processa remoções. Recusa IDs duplicados no mesmo bloco, estruturas
inconsistentes, identidade ambígua e mais de um teste candidato. Não presume
que o sink ou o player mantenham IDs anteriores.

Para as ligações, exige uma conexão ativa por AUX, com direção, nó e porta
corretos. Destinos extras ou divergências posteriores impedem a confirmação
integral, mesmo que exista um trecho anterior com 24 ligações correspondentes.
A tabela mostra o trecho com maior cobertura; divergências ficam no relatório.
Ausência de uma ligação não é tratada como confirmação de silêncio.

Chaves JSON duplicadas com valores idênticos geram ressalva; valores conflitantes
são recusados. Arquivos maiores que 32 MiB são recusados. O log `reproducao.txt`
é correlacionado por ID, destino e nome do WAV; essa comparação não prova
simultaneidade nem valida os bytes do arquivo reproduzido. Caminhos citados no
log não são abertos pelo importador.

A seção **3 • Captura PipeWire e prévia AUX0** mantém a validação do WAV local
e a prévia. O comando exibido inclui destino explícito, limite de tempo,
`node.dont-fallback`, `node.dont-reconnect` e as propriedades de canais já
previstas. É apenas texto: não existe botão de execução. O WAV de referência
permanece inalterado, com SHA-256:

```text
5aa6ce6d9b22de7269e8192409a52de7acf4b15cd5ceda0f1d7a06f1532f9eb1
```

## O que falta para controlar as saídas físicas

1. Estabelecer quais fontes e destinos internos cada controle representa,
   incluindo o roteamento atual Main Mix/Cue/DAW THRU e a atuação do firmware.
2. Obter uma medição observável em cada saída física, registrando cabos,
   roteamento, níveis, isolamento, limite de detecção e repetição.
3. Implementar e validar o transporte e o executor de controle real em etapa
   própria, usando o mapeamento demonstrado. Esta versão não os habilita.

Um LED apagado com o pulso preparado continua inconclusivo. O aplicativo não
aumenta o nível do sinal nem ajusta volume, matriz, clock ou Phantom.

## Validação

126 testes passaram, incluindo os 12 testes da classe de GUI, com display
virtual Xorg e Python 3.13/Tk 8.6. Os testes usam arquivos e backends simulados;
nenhum acesso à EVO, áudio ou escrita de configuração real foi realizado.
O registro completo está em [stage10-tests.txt](stage10-tests.txt).

Foram exercitados os arquivos fornecidos, IDs diferentes, atualizações parciais,
remoções, destinos divergentes, falhas de importação, escalas incompatíveis,
exportação sem dados antigos e preservação dos bloqueios. Os demais testes
continuam cobrindo mixer, cenas, volumes, leituras e registros existentes.
As telas novas foram renderizadas e inspecionadas; o hardware do operador
não está acessível neste ambiente de desenvolvimento.

Para repetir no computador local:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Sem display, os testes de GUI são explicitamente ignorados. Isso não substitui
uma conferência gráfica no Ubuntu nem um teste físico das saídas.
