# Etapa 8 — mapeamento das saídas físicas

Investigação em 28/10/2026. Somente leitura. Nenhum sinal, stream PCM,
escrita ALSA/USB/PipeWire, alteração de conexão, volume, ganho, firmware ou clock.
Não foi usado sudo nem executado evoctl.

## Evidências e correspondências confirmadas

- USB exato 2708:000a, sysfs 1-5, placa ALSA 2 nesta sessão (índices não persistentes).
- `/proc/asound/card2/stream0`: reprodução USB, interface 1, altset 1,
  endpoint 0x01 OUT, 24 canais S24_3LE, 24 bits; taxas anunciadas
  44100/48000/88200/96000. Status Stop no instante da leitura. Isso não
  comprova uma taxa atual nem a distribuição física em cada taxa.
- Captura USB distinta: interface 2, endpoint 0x81 IN, também 24 canais.
  Não confundir captura com os destinos de reprodução.
- `docs/pipewire-volumes-reais.txt` (captura anterior): sink Pro, hw:2,0,
  24 posições AUX0…AUX23 em audio.position e channelMap. AUX0 é a posição
  lógica zero, AUX23 a posição 23. Esta é uma associação de vetor de software,
  não uma confirmação de jack. IDs 63/placa 2 não devem ser reutilizados.
- Audient documenta oito saídas analógicas de linha, dois fones independentes
  e duas saídas ópticas. Essa capacidade não define a ordem dos canais USB.

| Objeto | Confirmado | Ainda desconhecido |
|---|---|---|
| AUX0…AUX23 (cada canal individual) | Posição no vetor da captura anterior | Tipo físico, conector e mix de destino |
| Analógicas 1…8 (cada jack) | Existência documentada | AUX correspondente e roteamento atual |
| Fone 1 | Main Mix ou Cue Mix selecionável; nível próprio | Seleção atual, canais L/R e AUX de origem |
| Fone 2 | Main Mix ou Cue Mix selecionável; nível próprio | Seleção atual, canais L/R e AUX de origem |
| Ópticas 1 e 2 | Existência documentada | Modo atual e distribuição dos AUX |
| Monitoração | Fones podem receber mixes do DSP | Nenhum AUX exclusivo confirmado para monitoração |

Nenhuma correspondência AUX → saída física foi confirmada. A GUI enumera todos
os 24 canais e cada um dos oito jacks analógicos separadamente, além dos fones
e ópticas. O inventário é documental offline nos dois modos, não sinaliza conexão
atual e não preenche os vínculos de execução dos faders.

## ALSA, USB e roteamento

Evidências brutas estão em `stage8-evidence/`: stream0, usbmixer e descritores
USB binários com listagem hexadecimal por offset. Foram copiados do kernel,
sem abrir o dispositivo USB para transferências de controle. O bcdDevice bruto
é 0x0130; não se presume que represente uma versão comercial de firmware.

Os descritores contêm duas configurações com blocos semelhantes. No primeiro,
o descritor AS em 0x028e vincula a reprodução ao terminal 2 e declara 24 canais,
com configuração espacial zero. O endpoint em 0x02a4 é 0x01. O descritor AS
de captura em 0x02c5 vincula ao terminal 22. Esses vínculos descrevem o fluxo
USB, não numeram as saídas traseiras. Unidades de processamento/extensão e
matrizes tornam inadequado assumir passagem direta por índice.

O usbmixer expõe unidades 60/61 com 24 controles cada, vetores de 6/4 valores,
ambas repetindo o rótulo “Analogue 5 Volume”. Não são 48 saídas nem evidência
de que AUX4 seja o jack 5. As unidades de clock Optical1/2 indicam fontes ou
validade de clock, não a ordem de reprodução. Não se consultaram comandos
proprietários para tentar resolver o roteamento.

`pw-dump` retornou `can't connect: Operation not permitted` nesta sessão.
`lsusb -v -d 2708:000a` falhou com `unable to initialize libusb: -99`.
Não houve tentativa de contornar permissões. Não foi possível obter aqui
links, monitores ou parâmetros atuais do PipeWire. A confirmação anterior de
leitura real permanece registrada; este relatório não a apresenta como leitura
atual. Não há evidência para classificar AUX0–7 como analógicos, AUX8–23 como
ADAT, ou reservar pares para fones. A soma das capacidades não comprova isso.

## Fontes do fabricante

Consultadas em 28/10/2026:

- [Manual EVO 16 — visão geral](https://docs.audient.com/evo16/overview/):
  capacidades físicas e controles independentes.
- [Atribuição dos fones](https://support.audient.com/hc/en-us/articles/12879121150356-How-do-I-assign-the-headphone-outputs-on-my-EVO-16):
  seleção Main Mix ou Cue Mix por fone. Essa flexibilidade impede deduzir
  um par AUX fixo sem observar a configuração específica.

## Primeiro teste físico — preparado, NÃO autorizado nem executado

1. Obter autorização explícita delimitando saída de linha 1 como ponto de
   medição, AUX0 como primeiro candidato (sem presumir correspondência),
   reprodução breve e criação temporária de rota, caso necessária. Autorizar
   também remoção da rota temporária ao terminar. Ajustes reais de nível,
   se necessários, exigem escopo explícito próprio.
2. Antes de tocar áudio, registrar novamente identidade USB, sink/sessão,
   perfil, mapa, taxa e links atuais. Fotografar/anotar a configuração DSP
   existente e todas as conexões. Se inacessível ou ambíguo, parar.
3. Preparação humana: desligar/desconectar caixas e amplificadores de todas
   as saídas que possam receber o sinal; retirar fones dos ouvidos e desconectá-los.
   Usar medidor de nível de linha de alta impedância no jack 1; não ligar a
   entrada de microfone com phantom. Não usar escuta como detector inicial.
4. Em ferramenta explicitamente autorizada, preparar vetor de 24 canais com
   apenas AUX0 contendo seno de 1 kHz a −60 dBFS, duração máxima de 1 segundo,
   início/fim suavizados, sem repetição automática; demais canais em silêncio.
   Não elevar volumes reais nem mudar clock, firmware, ganhos ou DSP.
   Confirmar que o destino é exatamente o sink validado e que não há downmix.
5. Executar uma única vez sob supervisão, com parada imediata disponível.
   Medir no jack 1. Ausência de sinal é inconclusiva: pode haver mute, mix,
   atenuação ou rota interna. Não aumentar nível nem testar outro canal
   automaticamente. Presença é apenas observação inicial, ainda pode haver
   mistura/duplicação por DSP.
6. Parar a fonte, remover somente conexões criadas para o teste e comparar
   o estado final ao inicial. Registrar AUX, jack, nível, taxa, perfil, DSP,
   instrumento, data e resultado. Repetir somente dentro de autorização clara.

Para completar o mapa, medir cada jack contra cada candidato, verificando
exclusividade e repetibilidade sob a mesma configuração. Manter associações
condicionadas ao perfil, taxa e DSP; não promover um resultado isolado a mapa
universal. Ópticas requerem receptor digital compatível e investigação separada.

Fone 1 e Fone 2 exigem sessões separadas, medição L/R com adaptador TRS e carga
adequados ao amplificador de fones, sem fones nos ouvidos. Registrar a seleção
Main/Cue de cada um; observar ambos e as linhas para detectar compartilhamento.
Não assumir que controle independente de volume implique canais USB exclusivos.
Qualquer alteração de seleção interna precisa de autorização própria.

## Implementação e validação

A aba Mapeamento físico tem rolagem nos dois eixos e 36 linhas documentais.
Não possui ações de áudio, escrita ou confirmação manual sem evidência.
Testes verificam cobertura de canais/conectores, fones separados, ausência de
associações automáticas e bloqueio de execução mesmo com authorized=True.
Teste de GUI verifica a tabela; é ignorado explicitamente sem display.
Resultado completo em `stage8-tests.txt`.
