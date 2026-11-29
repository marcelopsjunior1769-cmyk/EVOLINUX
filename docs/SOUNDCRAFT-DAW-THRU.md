# Soundcraft — DAW THRU

## Evidências de 22/11/2026

No relato de bancada do operador, as oito saídas apresentaram sinal físico nos testes individuais. Os seis diários `~/evo16-saidas-20261122-*.jsonl` documentam a programação USB, a conexão lógica e, quando fornecida, a identificação física abaixo. O sufixo do arquivo usa hora local e os eventos registram UTC.

| Jack | GET_CUR da rota | DAW THRU lido | Destino lógico ativo | Observação anotada | Diário local |
|---:|---|---|---|---|---|
| 1 | `0x0600` | `00` | AUX0 | `3=CH11`, divergente | 023917 |
| 2 | `0x0601` | `01` | AUX1 | `3=CH11`, divergente | 023917 |
| 3 | `0x0602` | `02` | AUX2 | Sem observação gravada | 020637 |
| 4 | `0x0603` | `03` | AUX3 | `4=CH11`, correspondente | 022416 |
| 5 | `0x0604` | `04` | AUX4 | `3=CH11`, divergente | 024621 |
| 6 | `0x0605` | `05` | AUX5 | `3=CH11`, divergente | 024621 |
| 7 | `0x0606` | `06` | AUX6 | `3=CH11`, divergente | 024621 |
| 8 | `0x0607` | `07` | AUX7 | `3=CH11`, divergente | 024621 |

A leitura do par 3/4 mostrou `02 03` às 02:06 e `41 03` às 02:24, com retorno a `41 42` em ambos. As sequências das demais saídas restauraram o vetor `3f 40 41 42 43 44 43 44`. Esse vetor descreve a unidade durante os ensaios. O modo consulta a unidade ao vivo para montar o backup.

Os oito eventos de conclusão registram um link ativo para o AUX da tabela. A estabilidade do estado PipeWire ficou inconclusiva para a saída 3 e retornou `state_unchanged=false` nas outras sete. As rotas USB e os volumes temporários tiveram eventos de restauração. O diário 023524 mostra AUX0 ocupado e restauração USB sem reprodução. O diário 023808 contém apenas início de sequência e de saída. O ensaio simultâneo deve confirmar a independência dos oito jacks e registrar a associação física de cada cabo.

## Operação

Execute, na raiz do projeto e no terminal da sessão gráfica, como usuário normal:

```bash
./testar-saidas-evo16 --soundcraft
```

Digite `CARREGAR` para autorizar a bridge temporária. O terminal compila e carrega o mesmo módulo com `EVO16_ROUTE_TEST` usado nos ensaios e o descarrega ao fechar a GUI. A janela abre na aba **Soundcraft — DAW THRU**. A opção direta `python3 -m evolinux --soundcraft` pressupõe pacote instalado ou `PYTHONPATH=src`, bridge já carregada e credencial sudo válida no terminal. Se a credencial expirar, reabra pelo lançador no mesmo ambiente. Mantenha a EVO 16 conectada e o sink Pro Audio ativo para conservar as identidades do backup.

- **Consultar** lê os oito bytes duas vezes e mostra a rota e o volume PipeWire de cada canal quando disponível.
- Selecione uma linha e use **DAW THRU na saída** ou **Rota original da saída**. Cada botão pede autorização. A bridge aceita somente transições entre DAW THRU do próprio jack e uma fonte reconhecida pelo filtro USB.
- **DAW THRU nas oito** pede uma autorização para o conjunto. Cada escrita usa comparação com a leitura anterior e verificação posterior.
- **Aplicar volume** altera o `channelVolumes` do AUX da saída selecionada em DAW THRU. Use valores lineares de 0 a 1. O ajuste ocorre com AUX0–AUX7 sem links, no perfil Pro Audio a 48 kHz.
- **Restaurar sessão** recupera as rotas e os volumes originais, com leitura de verificação. O backup persiste em `${XDG_STATE_HOME:-$HOME/.local/state}/evolinux/soundcraft.json`. Uma escrita interrompida pode ser recuperada pelo mesmo botão se a identidade e o estado observados corresponderem ao backup. Em caso de divergência, o arquivo fica disponível para conferência.

A escrita USB usa a unidade `0x33`, seletor `6`, interface `0`, canais `0–7`, firmware USB `0x0130`. O modo escreve apenas a rota dos jacks de linha e o vetor de volumes do sink validado. As consultas ALSA, os ajustes de clock e o Phantom mantêm seus fluxos existentes.

## Ensaio simultâneo no Ardour

1. Ligue os jacks 1–8 a oito entradas **de linha** diferentes da Soundcraft. Identifique os cabos nas duas pontas e anote as entradas abaixo. Feche a monitoração e use os medidores da mesa.
2. Com a reprodução desconectada, consulte o EVOlinux, autorize **DAW THRU nas oito** e confira `00 01 02 03 04 05 06 07`. Confira os volumes de AUX0–AUX7. Ajuste os canais zerados conforme necessário, começando baixo.
3. Crie uma sessão dedicada no Ardour a 48 kHz usando JACK sobre PipeWire (`pw-jack ardour`). Importe os oito WAV mono como novas pistas no início da sessão. Para regenerar os arquivos em outra pasta, execute `python3 tools/preparar-ardour-soundcraft.py /caminho/para/pasta-nova`. [Manual de importação do Ardour](https://manual.ardour.org/adding-pre-existing-material/import-dialog/)
4. Em **Window → Audio Connections**, remova as saídas automáticas do Master para a EVO 16 e as ligações das oito pistas ao Master da sessão de teste. Conecte cada pista diretamente a uma única porta de reprodução do sink Pro Audio da EVO 16. Confira a relação da tabela e deixe o metrônomo desligado. Registre a matriz de conexões. [Manual de conexões do Ardour](https://manual.ardour.org/ardours-interface/main-menu/Window-menu/)
5. Reproduza desde o início. Cada pulso individual deve aparecer apenas na entrada anotada. Entre **19 e 22 s**, os oito medidores devem mostrar sinal ao mesmo tempo. Os WAVs têm bordas suavizadas, pico de −30 dBFS e frequências distintas. Registre entradas adicionais, ausências e uma foto dos oito medidores durante a janela simultânea.
6. Pare a sessão e desconecte as oito pistas da EVO 16 ou feche o Ardour. Autorize **Restaurar sessão** e confira o vetor USB e os volumes originais.

| Jack | PipeWire | Pulso individual | Frequência | Entrada Soundcraft | Sinal individual | Sinal 19–22 s |
|---:|---|---|---:|---|---|---|
| 1 | AUX0 | 2–3 s | 450 Hz | | | |
| 2 | AUX1 | 4–5 s | 550 Hz | | | |
| 3 | AUX2 | 6–7 s | 650 Hz | | | |
| 4 | AUX3 | 8–9 s | 750 Hz | | | |
| 5 | AUX4 | 10–11 s | 850 Hz | | | |
| 6 | AUX5 | 12–13 s | 950 Hz | | | |
| 7 | AUX6 | 14–15 s | 1050 Hz | | | |
| 8 | AUX7 | 16–17 s | 1150 Hz | | | |

## Ensaio interativo de ganho e mute por software

Use os mesmos WAVs e conexões do ensaio acima. No Ardour, marque **19–22 s**
como intervalo de loop e inicie a reprodução. Na Soundcraft, use oito
entradas de linha distintas, identificadas por jack, com a monitoração fechada.
Execute no terminal da sessão gráfica:

```bash
./testar-saidas-evo16 --simultaneo
```

Digite `CARREGAR` para a bridge temporária. O ensaio só consulta a matriz USB.
Se o DAW THRU dos oito jacks ainda não estiver ativo, o ensaio encerra e
mostra as rotas lidas. Aplicar ou restaurar uma rota exige autorização expressa
para a escrita USB pelo modo Soundcraft existente.

Após `TESTAR`, confira os pulsos individuais entre **2 e 17 s**. Cada pulso
deve aparecer só na entrada correspondente. Volte ao loop de **19–22 s** e
confira os oito medidores ativos. Para cada jack, observe queda de cerca de
12 dB, silêncio e retorno ao nível de referência. Os outros sete medidores
devem manter seus níveis. Registre desvios ou leituras inconclusivas no prompt.

O teste usa `softVolumes` do sink Pro Audio no PipeWire. A referência
temporária é 0,5, a redução é 0,125 e o mute usa ganho zero naquele canal.
O ensaio verifica os oito links ativos do Ardour e o vetor completo após
cada ajuste. O diário `~/evo16-simultaneo-*.jsonl` combina essas leituras
com as observações da Soundcraft. A leitura do vetor confirma o ajuste lógico.
O efeito analógico é confirmado nos medidores.

A restauração de ganho é automática ao terminar ou interromper. Se ficar
pendente, execute no mesmo terminal, com o mesmo sink ainda presente:

```bash
PYTHONPATH=src python3 -B -m evolinux.simultaneous_output_test --restaurar
```

Esse comando restaura somente o vetor de ganho por software.
