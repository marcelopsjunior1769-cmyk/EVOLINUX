# Primeiro teste até a mesa

Coletar no terminal normal, nesta pasta, sem sudo:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m evolinux.output_probe collect
```

O comando só lê e cria um JSON novo na raiz. Inclui identidade USB,
ALSA/PipeWire, portas, volumes, conexões e leituras da bridge ou seus erros.
A reprodução continua sem comando CLI público até a confirmação do teste.

Proposta pendente: AUX0 como candidato lógico, destino físico ainda a identificar
pelos cabos da mesa; 1 kHz, um segundo, pico −60 dBFS, rampas 10 ms, 23 canais
silenciosos. Nenhuma mudança nos volumes do sink, Speaker ou matriz EVO.
Fim natural, Ctrl+C e watchdog; encerra só o player próprio e seus links.
AUX0 não significa saída traseira 1. Ausência no medidor não elimina a rota.

É necessário informar quais jacks chegam a quais entradas e o modelo da mesa,
com observação do medidor e monitoração fechada. Depois da nova leitura e dessa
informação será solicitado consentimento específico. Nenhum consentimento foi
presumido pelo desenvolvimento do transporte.

Implementação e limites: [continuidade](CONTINUIDADE.md), etapa 15.

## Revisão de observabilidade

A repetição de −60 dBFS sem conhecer o indicador não fecha o diagnóstico.
`output_levels.py` agora exige um orçamento de nível fundamentado antes de executar.
Speaker 0 é valor relativo relatado, não 0 dB; a matriz permanece desconhecida.
A proposta alternativa −30 dBFS/3 s está bloqueada e não autorizada, aguardando
coleta atual visível, cabos/mesa e sensibilidade do indicador. Não há aumento
progressivo automático, nem mudança de Speaker ou PipeWire implícita.

A referência oficial das saídas de linha é 0 dBFS = +12 dBu:
https://docs.audient.com/evo16/specifications/
Com AUX0 histórico 0.970315 e nenhuma perda adicional, −60 dBFS corresponderia a
−48.26 dBu; −30 dBFS a −18.26 dBu. Ganho Speaker/matriz desconhecido invalida
qualquer garantia de visibilidade. Veja etapa 16 da continuidade.

## Suíte Soundcraft para as oito saídas analógicas

Execute na pasta do projeto. Sem `--setup`, a suíte só coleta e registra
a correlação ALSA/PipeWire, sem gerar áudio.

```bash
PYTHONPATH=src python3 -B -m evolinux.validate_analog_outputs \
  --output "inventario-soundcraft-$(date +%Y%m%d-%H%M%S).jsonl"
```

| Par esperado | DAW THRU Windows | Canais PCM ALSA (base 1) | Portas PipeWire |
| --- | --- | --- | --- |
| 1/2 | 1/2 | 1/2 | AUX0/AUX1 |
| 3/4 | 3/4 | 3/4 | AUX2/AUX3 |
| 5/6 | 5/6 | 5/6 | AUX4/AUX5 |
| 7/8 | 7/8 | 7/8 | AUX6/AUX7 |

O cruzamento confere o PCM de reprodução da EVO 16, o endpoint USB OUT,
a ordem AUX do formato e o índice de cada porta. O diário guarda também
o quadro da captura Windows, o endereço e o payload histórico de cada lado.
A tabela descreve a hipótese DAW THRU. O teste usa a rota vigente no hardware,
que não é consultada nem alterada pela suíte.

Para testar, passe `--setup soundcraft.json` e um novo caminho em `--output`.
O JSON de configuração usa `equipment` para descrever cabos, mesa e monitoração
e `outputs` para os parâmetros por conector, com chaves de `"1"` a `"8"`.
Cada conector aceita `peak_dbfs` (padrão −60), `duration_seconds` (padrão 1)
e um objeto `measurement` com os campos abaixo. Preencha as medidas e suas
fontes com os dados da montagem real. Um conector sem orçamento suficiente
fica inconclusivo e seu sinal é bloqueado.

| Campo em `measurement` | Dado |
| --- | --- |
| `reference_dbu`, `reference_source` | Referência dBu a 0 dBFS e sua fonte |
| `evo_gain_db`, `evo_gain_source` | Ganho observado no caminho EVO e sua fonte |
| `receiver_gain_db` | Ganho na entrada da Soundcraft |
| `indicator_threshold_dbu`, `indicator_source` | Limiar do medidor e sua fonte |
| `margin_db` | Margem exigida acima do limiar |

Para cada sinal, mantenha a monitoração fechada e digite `AUTORIZO` somente
quando estiver pronto para observar os medidores. Confirme os cabos entre
os jacks da EVO e as entradas da mesa. Registre todos os que receberam o
sinal no formato `3=CH11` ou `3=CH11,4=CH12`. Use `nenhum` quando não
vir sinal ou `?` quando não puder concluir. Um par exige observações
consistentes nos dois lados, em entradas distintas da mesa. A ausência de sinal fica registrada sem
concluir ausência de rota. Ctrl+C encerra o player próprio e preserva
o diário parcial. A suíte não escreve em controles USB, ALSA ou PipeWire.

## Ensaio inicial 3/4 e restauração do PipeWire

O inventário de 21/11/2026 identifica o sink EVO 16 `pro-output-0`,
PCM `hw:2,0`. O vetor `channelVolumes` tem zero em AUX2–AUX5 e
AUX7. AUX6 vale 0,000052 (cerca de −85,7 dB). `softVolumes` vale
1 nos 24 canais, o volume global vale 1 e `mute` e `softMute` estão
desligados. AUX2 e AUX3 estavam livres. O único link de reprodução
para esse sink terminava em AUX1 e vinha do auditioner do Ardour.

As coletas de 9 e 10 de novembro já mostram os mesmos valores de AUX2–AUX7.
O estado local do WirePlumber em `~/.local/state/wireplumber/restore-stream`
contém o mesmo padrão para o nome exato do sink. O valor persistido de
AUX6 é aproximadamente 0,0000518001, compatível com o arredondamento
do inventário. Isso sustenta a persistência do ajuste no host. A origem
da primeira alteração permanece desconhecida. Veja a documentação sobre
[estado persistido do WirePlumber](https://pipewire.pages.freedesktop.org/wireplumber/daemon/locations.html).

O vetor de reprodução do PipeWire atua no caminho PCM do host. O Main
interno da EVO 16 é uma leitura USB separada e tem correlação com o painel.
O ganho elétrico nas saídas 3/4 e a rota USB ativa continuam desconhecidos.
Os mapas Windows associam DAW THRU 3/4 a AUX2/AUX3 como hipótese a testar.
A rota USB, o Main da EVO e o estado global do PipeWire devem permanecer
como encontrados durante o ensaio.

### Antes da alteração e do sinal

1. Fazer nova coleta no terminal da sessão gráfica com `evolinux.output_probe collect`.
   Guardar perfil, mapa, número de série do objeto PipeWire, identidade USB,
   links, os 24 valores de `channelVolumes` e de `softVolumes`, mutes e
   volume global. Usar essa coleta como referência de restauração.
   Se o nó atual divergir do histórico, recalcular o plano a partir do atual.
2. Confirmar que AUX2 e AUX3 continuam livres. Se ambos ainda estiverem zerados,
   o plano provisório usa fator linear 1,0 somente nessas duas posições
   durante o ensaio. Preservar os outros 22 valores, os demais parâmetros
   e os links existentes. O fator 1,0 deixa passar o nível do gerador sem
   reforço nessa camada. Pedir autorização explícita para a alteração
   temporária e a restauração subsequente antes de aplicar o vetor.
3. Reler o nó após a alteração e conferir o vetor completo e os demais
   parâmetros. Se houver divergência, interromper o ensaio e comparar
   com a coleta inicial antes de tentar qualquer restauração.
4. Com monitoração fechada, usar a rota em vigor e testar AUX2 e AUX3
   separadamente. O ponto de partida é 1 kHz, 1 s, pico de −60 dBFS
   e silêncio nos demais canais. Confirmar o orçamento de nível para a
   Soundcraft antes de solicitar a autorização para cada sinal. Registrar
   a entrada observada para cada conector, múltiplas entradas, ausência
   de indicação ou observação inconclusiva. Manter o mesmo nível durante
   o par. Qualquer revisão de nível exige nova autorização.

### Restauração

Ao concluir, recusar um sinal ou interromper o ensaio, encerrar primeiro
o player do teste. No mesmo nó e mapa, conferir se o estado atual ainda
corresponde ao estado temporário verificado. Restaurar apenas as duas
posições a partir da coleta inicial da sessão, mediante a autorização
obtida no passo 2. Se os valores iniciais forem os do inventário, AUX2
e AUX3 voltam a 0,0. Reler o vetor completo e comparar os 24 valores,
os mutes, o volume global e os links com a coleta inicial. Guardar as
leituras inicial, temporária e final. Se a sessão tiver mudado ou outra
aplicação tiver alterado o estado, parar e revisar a diferença antes
de escrever. Evitar sobrescrever a configuração persistida como atalho
para a restauração.

### Comando interativo 3/4

Em um terminal normal da sessão gráfica do Ubuntu Studio, execute:

```bash
cd "$HOME/Documentos/CODEX/EVOLINUX-0.5.1" && PYTHONPATH=src python3 -B -m evolinux.probe_output_pair
```

O comando identifica o PCM Pro Audio da EVO 16 e confere a ausência de rotas
ALSA de mixer no perfil. O ajuste temporário é um parâmetro de volume do nó
PipeWire. Se o dispositivo estiver ocioso e o formato estiver vazio, o
comando exige que a leitura do grafo indique 48 kHz e pede `NEGOCIAR`
para abrir um fluxo silencioso temporário em uma porta AUX livre.
Digite `AJUSTAR` quando solicitado para autorizar o ajuste e a restauração.
Com o formato do dispositivo confirmado a 48 kHz, digite `TOCAR`
separadamente para cada sinal. Este comando usa um único nível fixo
de −60 dBFS por 1 s. Se o medidor ficar abaixo do limiar, registre
`nenhum` e trate o teste como inconclusivo.

Para o ensaio progressivo, acrescente `--progressivo` ao comando.
O roteiro testa AUX2 e AUX3 a −60 dBFS, em seguida a −45 dBFS e depois
a −30 dBFS, com 3 s por sinal. Cada reprodução exige um novo `TOCAR`
(maiúsculas ou minúsculas). Uma recusa encerra a sequência. O diário
registra o link ativo do player para a porta AUX durante o tom quando
ele é observado. A indicação da Soundcraft é registrada separadamente
pelo operador. As escritas USB de controle continuam bloqueadas.

O diário `ensaio-aux2-aux3-*.jsonl` guarda os 24 valores antes de qualquer
alteração. A restauração é conferida pela leitura do PipeWire, com a precisão
numérica exposta pelo `pw-dump`. O comando tenta restaurar também ao recusar
um sinal ou interromper pelo terminal. Se o estado tiver mudado fora do
ensaio, o diário registra a restauração pendente para revisão.

## Confirmação de DAW THRU nas saídas 3/4 pelo Ubuntu Studio

**Estado de partida.** Os diários de 21/11 registram links ativos durante
os tons e ausência de indicação na Soundcraft até −30 dBFS. Faltam
amostras medidas no endpoint. O último diário registrou restauração
pendente. O arquivo persistido do WirePlumber voltou a mostrar o vetor
original do diário, inclusive AUX2 e AUX3 em zero. Confira a sessão ao vivo
antes de aplicar qualquer ajuste. O PCM estava fechado na coleta atual.

**Leitura do hardware.** O pacote Windows tem PCAPs e TSVs reduzidos.
Em `routing-all-evo16`, os quadros 127688 e 127694 registram OUT CUR
`0x21/0x01`, `wIndex=0x3300`, um byte por saída, com
`wValue=0x0602 → 02` e `0x0603 → 03` em DAW THRU.
Os TSVs consultados não contêm o IN CUR correspondente. O descritor
da unidade 51 apresenta `bmControls=0`. O suporte à leitura depende
do firmware. O leitor do Ubuntu reutiliza o módulo somente leitura
e tenta IN CUR `0xa1/0x01` nesses dois endereços, duas vezes cada.
No terminal do Ubuntu Studio, execute:

```bash
./ler-rota-3-4
```

Se necessário, o comando pede `CARREGAR` para compilar e carregar ou
substituir a bridge. A versão `2-route34` mantém a ABI2. A consulta usa
sudo para abrir o dispositivo em modo somente leitura. Se a primeira leitura
falhar, o comando informa a saída e o erro e encerra.

STALL, tamanho inesperado, bytes divergentes ou par desconhecido bloqueiam
a mudança. Um par conhecido e estável é candidato a pré-imagem. A primeira
transição precisa confirmar que a leitura acompanha a alteração real. O
[EVO 16 Remote](https://github.com/djenttleman/evo16-API-web) é uma referência
macOS de transporte, medidores e controles. A cópia local da referência
de protocolo registra leitura de um byte na mesma unidade e seletor para
o loopback (canais 22/23). A leitura analógica 3/4 continua por validar.

**Mudança reversível proposta.** Com a reprodução parada, guardar os bytes
originais dos dois canais, a identidade da EVO e a evidência da leitura.
Mediante autorização USB específica para aplicar e restaurar, a operação
deve limitar a escrita aos dois endereços acima, conferir `02/03` em leitura
e restaurar o par original ao término. Se a segunda escrita falhar, verificar
o estado e restaurar o primeiro byte quando corresponder à alteração feita
pelo ensaio. Em caso de reconexão ou divergência externa, parar e reavaliar
a identidade e o estado antes de restaurar. Fazer a releitura final dos dois
bytes. A alteração proposta é volátil, sem salvar standalone. Clock e phantom
ficam fora da transação. O executor de escrita ainda depende de leitura
comprovada no equipamento. [Roteamento oficial da Audient](https://docs.audient.com/evo16/evo-mixer-routing/)

**Ensaio na Soundcraft.** Ligar os jacks 3 e 4 a duas entradas de linha
separadas, identificar ambas e fechar o master/monitoração. Verificar os
dois caminhos de medição com uma referência conhecida em PFL, se disponível.
O DAW THRU contorna o volume da EVO nessas saídas. Usar o menor nível
observável na mesa. Reutilizar o ensaio interativo acima, com autorização
para o ajuste temporário do host e autorização específica para cada tom.
Começar em −60 dBFS. Usar um tom por vez e conferir que só o PFL da entrada
esperada indica sinal. Registrar ambas as leituras para ambos os tons.
AUX2 deve aparecer apenas no jack 3 e AUX3 apenas no jack 4.

Durante as duas janelas autorizadas, capturar com usbmon no host, filtrando
pelo barramento e endereço atuais da EVO. No Wireshark, selecionar as
submissões isócronas OUT do endpoint `0x01` e exportar os payloads completos
dos pacotes isócronos em ordem, excluindo metadados, padding, lacunas e
conclusões duplicadas. Usar arquivos separados por janela de tom. Confirmar
o formato ALSA ativo `S24_3LE`, 24 canais, antes de analisar o PCM bruto.
O script mede picos e RMS por canal a partir desses payloads:

```bash
PYTHONPATH=src python3 -B -m evolinux.measure_output_pcm aux2.pcm
PYTHONPATH=src python3 -B -m evolinux.measure_output_pcm aux3.pcm
```

A comparação dos níveis dos 24 canais verifica o sinal entregue ao USB e
eventual duplicação. As duas observações na mesa verificam os jacks. Se o
USB mostrar os canais isolados e a mesa ficar sem indicação, usar a referência
PFL para separar limite de medição de falha no caminho analógico.

## Evidências dos ensaios de 22/11/2026

Os diários registram a mesma EVO 16, USB `2708:000a`, revisão
`0130`, barramento 2 e endereço 11. Os valores USB abaixo estão em hexadecimal.

| Saída e diário | Roteamento observado durante o tom | Sinal na Soundcraft |
| --- | --- | --- |
| 3 · `~/evo16-saidas-20261122-020637-464790.jsonl` | Par 3/4 em `02/03`. O byte `02` apareceu exclusivamente no jack 3 entre os oito jacks de linha. Link ativo para `playback_AUX2`. | O operador relatou sinal apenas no jack 3, ligado ao CH11, entre as saídas observadas. O diário encerrou antes do tom da saída 4. |
| 4 · `~/evo16-saidas-20261122-022416-961636.jsonl` | Par 3/4 em `41/03`. O byte `03` apareceu exclusivamente no jack 4 entre os oito jacks de linha. Link ativo para `playback_AUX3`. | O evento `observacao` registra `4=CH11`, a entrada esperada e a única indicada com sinal nesse ensaio. |

Nos dois ensaios, a leitura final confirmou a restauração da rota original
`41/42` em 3/4 e do estado do PipeWire registrado antes do ajuste. O executor
encerrou ambos com `Reprodução ou destino PipeWire inconclusivo`. O primeiro
diário registra o link ativo sem o campo `state_unchanged`. O segundo
registra o link ativo e `state_unchanged: false`. Os diários não identificam
qual campo mudou. As observações confirmam sinal físico em 3 e 4 em ensaios
separados, ambos no CH11. A independência em duas entradas simultâneas
permanece sem confirmação.

As leituras durante os dois tons também registraram `3f/40` em 1/2 e
`43/44` em ambos os pares 5/6 e 7/8. Esses bytes documentam as rotas
observadas nos ensaios e servem de referência para a restauração. O comando
lê novamente a rota atual antes de cada teste.

## Teste individual ou em sequência

Abra um terminal normal na sessão gráfica. Use `--saida N` para testar um
jack de 1 a 8. Repita a opção na ordem desejada. Para testar as seis saídas
pendentes na Soundcraft:

```bash
cd "$HOME/Documentos/CODEX/EVOLINUX-0.5.1" && ./testar-saidas-evo16 --saida 1 --saida 2 --saida 5 --saida 6 --saida 7 --saida 8
```

`CARREGAR` autoriza uma compilação e um carregamento da bridge temporária
por sessão. O comando descarrega a bridge ao sair e usa um único diário JSONL
para toda a sequência.

Para cada jack, confirme o preparo da mesa com `PRONTO`. O comando lê a
matriz de linha duas vezes, grava a rota original e pede
`AUTORIZO DAW THRU N`. Após verificar a seleção temporária, pede a entrada
ligada ao jack, `AJUSTAR` quando o PipeWire precisa de ajuste e `TOCAR`
para o tom de 1 kHz, 3 s, a −30 dBFS. Registre todos os jacks com indicação
na mesa quando solicitado. O próximo teste começa após a verificação da
restauração. Rota desconhecida, mudança externa na matriz ou restauração
pendente encerram a sessão. Uma observação inconclusiva com restauração
verificada permite continuar e aparece no resultado por saída.
