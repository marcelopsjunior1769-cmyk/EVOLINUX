# Etapa 7 — oito saídas independentes

A aba **Saídas** apresenta oito faders virtuais, valores dB/lineares, mute,
indicadores de conexão e canal não confirmado. Os quatro vínculos opcionais
começam desligados; ativá-los não sincroniza volumes existentes. Movimentos e
mute seguintes afetam apenas o membro escolhido ou os dois membros vinculados.
Os faders indicam atenuação virtual, não volume físico medido. Fones 1 e 2
permanecem em seção separada, sem associação a conectores ou AUX.

A captura real da etapa 6 alimenta a tabela de 24 canais no modo padrão.
É identificada como **CAPTURA OFFLINE**, nunca como conexão atual. A prévia
lógica explícita permite simular −3 dB em qualquer canal e restaurar em memória.
Escolher AUX no diagnóstico não confirma uma associação física.

Com `--real`, a aba consulta inicialmente os valores atuais em uma thread e
permite atualizá-los pelo botão de leitura. Não há leitura de hardware no modo
padrão. `pw-dump` descobre o nó associado à EVO pelo parser existente;
`pw-cli info <ID>` e `pw-cli enum-params <ID> Props` consultam identidade,
channelMap, channelVolumes e softVolumes. Não existe ID 63 fixo na descoberta.
Uma segunda consulta de identidade rejeita troca de sessão durante a leitura.
A validação conservadora exige o perfil e os 24 AUX observados na etapa 6.
Erros, ambiguidade, reconexão e mudanças de mapa bloqueiam planos; novas
leituras descartam planos anteriores. Uma leitura pontual não é monitoramento
contínuo nem uma transação atômica.

## Garantias e limites

`PhysicalMapping` separa número da saída física, canal lógico, confirmação e
sua evidência. Todas as oito associações começam vazias e NÃO CONFIRMADAS.
Nenhum mapeamento físico foi confirmado nesta etapa. A interface não oferece
um botão para alegar confirmação sem evidência.

`plan_channels` prepara uma alteração relativa em um ou dois índices explícitos,
com validação de identidade, mapa e vetores herdada da captura. Mantém os outros
23/22 objetos Decimal e o outro vetor intactos, preserva zeros e suporta mute
virtual. `OutputController.prepare` bloqueia destinos físicos sem mapeamento
confirmado e leitura correspondente. As vinculações selecionam apenas dois
canais, sem alterar outros pares. Os testes de mapeamento confirmado usam
fixtures sintéticas, sem declarar evidência sobre o hardware.

`ChannelPlan.comparison` verifica os 24 valores antes/depois; `restore` rejeita
mudanças externas de valores, identidade, mapa ou contexto. A restauração da
GUI opera apenas sobre o estado virtual esperado. Nenhuma restauração real é
executada. Capturas textuais com seis casas decimais não preservam os bits
float32 omitidos por pw-cli. A preservação exata garantida é a dos valores em
memória, não uma garantia de transporte ou de independência audível.

`PipeWireExecutor` foi reservado como interface de execução, desativado por
padrão e sem transporte de escrita. Sempre lança PermissionError, inclusive se
seu atributo enabled for alterado ou authorized=True for fornecido. Não há
opção CLI ou botão que habilite escrita nesta etapa.

## Semântica da versão instalada

Consultas locais: `pw-cli --version` informa biblioteca compilada/vinculada
**1.0.5**; `dpkg-query` informa `pipewire 1.0.5-1ubuntu3.3`. Headers de
desenvolvimento locais não estão disponíveis. Foi inspecionado o
[código oficial da tag 1.0.5](https://github.com/PipeWire/pipewire/blob/1.0.5/spa/plugins/audioconvert/audioconvert.c),
particularmente apply_props e set_volume: ambos os arrays aceitam valores
individuais; softVolumes ativa have_soft_volume e receber apenas channelVolumes
pode desativá-lo. set_volume escolhe um dos vetores segundo esse estado.
A [API SPA](https://docs.pipewire.org/group__spa__param.html) descreve valores
lineares por canal. Os dB exibidos são 20 log10(valor), com zero como −∞.

A tag upstream não prova eventuais patches Ubuntu nem a cadeia de processamento
ativa da EVO. A escolha segura do vetor para escrita continua pendente. Não se
pode inferir o volume efetivo pela multiplicação automática dos dois arrays,
nem comprovar independência audível pela comparação dos números.

## Verificação local

`PYTHONPATH=src python3 -m unittest discover -s tests -v`

78 testes descobertos: **70 aprovados, 8 ignorados, zero falhas**. Oito dependem
de janela Tk e foram ignorados por display inacessível; Xvfb não está disponível.
Os callbacks novos também são testados sem display. Log: `stage7-tests.txt`.
Testes cobrem oito controles, todos os vínculos, todos os índices individuais
e pares, zeros, mute, desconexão, erros, mudança/reuso de IDs, ambiguidade,
restauração, concorrência detectável e bloqueio incondicional do executor.

Uma consulta somente leitura neste ambiente retornou:
`pw-dump: can't connect: Operation not permitted`. Portanto não foi possível
validar a leitura ao vivo nem a aparência da janela aqui. Não houve escrita,
teste físico, alteração de roteamento, clock, serviços ou configuração.

## Recuperação e execução

Backup anterior às alterações: `recovery/evolinux-before-stage7.tar.gz`, cópia
de `/tmp/evolinux-before-stage7.tar.gz`.
SHA-256: `4ed93c0556b818076239d7fbd994c87a7594fae491e4c0d0eef330a14c9a5b9f`.
O arquivo inclui todos os arquivos comuns anteriores; os diretórios de controle
restritos .git/.agents/.codex/.aws não foram alterados nem incluídos. O diretório
.git exposto não é um repositório utilizável; nenhum arquivo existente foi apagado.
Extraia o backup em outro diretório para comparar/recuperar sem sobrescrever o
trabalho atual.

Abrir: `PYTHONPATH=src python3 -m evolinux`.
Leitura de hardware opcional: `PYTHONPATH=src python3 -m evolinux --real`.

Antes do primeiro teste físico ainda faltam: autorização expressa do usuário;
confirmação independente dos conectores; identificação da cadeia/semântica local;
leitura fresca com precisão adequada; política float32; revisão e implementação
de transporte mínimo autorizado; coordenação com escritores externos (não há
compare-and-swap comprovado), verificação numérica e audível e restauração
condicional. As condições detalhadas da etapa 6 continuam válidas.
**O primeiro teste físico não foi executado.**
