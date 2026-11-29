# Etapa 4 — canais e preparação do mixer real

Implementação em 27/10/2026, versão 0.4.0, na pasta
`~/EVOLINUX`.

## Mapeamento e limites confirmados

A leitura direta de `/proc/asound/card2/stream0` identifica Audient EVO16,
USB `usb-0000:00:14.0-5`, e informa:

| Direção USB | Interface / endpoint | Canais | Formato | Estado |
| --- | --- | --- | --- | --- |
| Playback | 1 / 0x01 OUT | 24 | S24_3LE, 24 bits | Stop |
| Capture | 2 / 0x81 IN | 24 | S24_3LE, 24 bits | Stop |

Esses dados descrevem as interfaces de streaming e não o mixer interno ou
conectores. O arquivo não fornece nomes físicos para os 24 canais.

| Canais | Correspondência física confirmada nesta etapa |
| --- | --- |
| 24 de captura | Não identificada individualmente |
| 24 de reprodução | Não identificada individualmente |
| Portas de monitor | Retorno lógico identificado por `port.monitor`; sem associação física presumida |

As contagens PipeWire de 24 captura, 24 reprodução, 24 monitores e 4 conexões
foram fornecidas no pedido. Não puderam ser revalidadas aqui: o `pw-dump`
retornou código 255, `can't connect: Operation not permitted`. Nenhum dump
real com aliases de canais estava disponível. Não se pode confirmar, por
exemplo, que AUX0 é entrada analógica 1 ou que AUX8 inicia ADAT.

O novo modelo mantém nó/porta ID, nome, alias e `audio.channel`. Associa links
pelos IDs globais dos extremos, com normalização de números/texto, e exibe
nomes dos pares e estado original (active, paused, error etc.). Ausência de
links significa apenas “Sem links no snapshot”, sem inferir sinal ou silêncio.
IDs são efêmeros e não constituem identidade física persistente.

Rótulos explícitos ADAT, S/PDIF, AES, digital ou Analog/Analogue são classificados
como evidência de metadados, sempre com “conector não verificado”. Rótulos
conflitantes permanecem não identificados. AUX, FL/FR e números não permitem
classificação analógica/digital. Não há mapa fixo baseado em especificações
comerciais ou documentação antiga.

## Frequência de amostragem

O arquivo de streaming lista **44100, 48000, 88200 e 96000 Hz** como taxas
suportadas em ambas as direções. `Status: Stop` foi observado no instante da
consulta; não há taxa em execução informada. Não é possível concluir 48 kHz
como taxa atual nem determinar o clock físico.

A GUI mantém a leitura existente de `Format.rate` (negociado), `audio.rate` e
`node.rate` (declarados), e clock do grafo em categorias distintas. `EnumFormat`
não vira taxa atual. Ausência ou erro limpa dados anteriores e mostra frequência
não informada. A leitura proc acima foi apenas investigação manual, sem novo
polling ou dependência de índice ALSA fixo na aplicação.

## Arquitetura e segurança

A aba Mixer real compartilha o snapshot e o ciclo de atualização PipeWire já
existentes. Listas separadas têm rolagem vertical/horizontal e ordenação natural
dos nomes, sem impor 24 canais em perfis diferentes ou em erro. Monitores não
são duplicados como entradas/saídas. O simulador, cenas, ALSA e diagnóstico
PipeWire continuam disponíveis.

`real_mixer.py` é uma projeção pura de metadados. `MeterSource` define somente
um protocolo futuro e `MeterReading` identifica nó/porta, com pico opcional.
`None` indica indisponibilidade. Não há implementação, instância ou worker de
captura: a GUI mostra medidor indisponível. Uma futura integração deverá lidar
com remoção de IDs e invalidar leituras antigas, além de ter autorização própria
para abrir áudio.

Nenhum stream, link ou objeto PipeWire foi criado. Não foram alterados ganhos,
volumes, clock, firmware, configurações ou serviços. Nenhum comando USB de escrita,
sudo ou evoctl foi utilizado. O único comando de áudio executado na investigação
foi `pw-dump`; o restante foi leitura de arquivo proc e testes com fixtures/mocks.

## Validação

`PYTHONPATH=src python3 -m unittest discover -s tests -v`

42 testes descobertos: **37 aprovados, 5 ignorados**, nenhuma falha. Os cinco de
widgets precisam de display; Tk não conseguiu conectar a `:0`. A validação visual
em sessão gráfica permanece pendente. Testes novos cobrem 24+24 canais, exclusão
de monitores, ordenação natural, classificação conservadora, IDs de conexões,
extremos/estados, ausência de medição e limpeza de linhas/taxas após erros e
desconexão. O teste de widgets existente foi ampliado para a nova aba.

## Abrir

```bash
cd ~/EVOLINUX
PYTHONPATH=src python3 -m evolinux --real
```
