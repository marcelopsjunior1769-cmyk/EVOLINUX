# Etapa 5 — arquitetura de volumes de saída

Versão 0.5.0, 27/10/2026. Implementada em
`~/EVOLINUX`.

## Resultado da investigação

O único comando real executado foi `pw-dump`, com timeout, somente leitura.
Retornou **255 — can't connect: Operation not permitted**. Não houve tentativa
de contornar permissões ou modificar o sistema. Portanto, **nenhuma saída
física da EVO 16 teve o controle de volume por software confirmado nesta etapa**.

| Destino / capacidade | Resultado |
| --- | --- |
| Nós EVO Audio/Sink com softVolumes + channelMap válidos | Candidatos a controle por canal; dependem da leitura real |
| Pares de índices consecutivos de um vetor válido | Podem ser planejados separadamente; independência efetiva ainda não testada |
| Nós com apenas volume ou channelVolumes | Insuficiente para garantir atenuação por software; podem envolver controle de hardware |
| 24 canais de reprodução anteriormente enumerados | Número de portas não comprova 24 controles independentes |
| Saídas analógicas/digitais e fones 1/2 | Correspondência física não confirmada |
| Portas de captura e monitor | Excluídas dos destinos de volume de reprodução |

PipeWire documenta `softVolumes` como array de volumes **lineares**, um por
canal, e `channelMap` como mapa de canais. O planejador usa exclusivamente
`softVolumes` para evitar tratar `channelVolumes` como garantia de processamento
por software. Isso é uma capacidade da API; sua presença em Props não comprova
permissão de escrita, efeito no áudio ou independência no perfil concreto da EVO.
Nenhum teste de escrita foi realizado.

Não são criados sinks virtuais, filtros, streams, rotas ou perfis alternativos.
Se os nós expostos não oferecerem softVolumes, será necessário investigar outras
arquiteturas por software em etapa futura, sem habilitá-las automaticamente.

## Implementação

`volume.py` contém apenas funções puras, dataclasses e estado local:

- `inspect_outputs`: recebe o snapshot já associado à EVO pelo parser existente;
  filtra Audio/Sink e examina Props. Rejeita arrays inválidos, valores negativos,
  booleanos, NaN/Inf, mapa ausente, repetido ou com tamanho divergente e múltiplos
  objetos Props ambíguos. Ausência de informação resulta em “Investigar”.
- `VolumeSimulation`: 12 pares lógicos mais dois controles de fones independentes.
  Os 12 pares representam a simulação dos 24 canais conhecidos, sem impor essa
  quantidade à descoberta real. Não se presume que os fones ocupem canais extras
  ou compartilhem qualquer par.
- `plan_volume`: valida −60 a 0 dB e calcula `10 ** (dB/20)`. −60 dB não é mute.
  No destino virtual, produz somente descrição local. Num destino candidato,
  copia o vetor atual e substitui dois índices, preservando todos os demais.
  O plano mostra nó, serial quando disponível, mapa, operação abstrata
  `Node.set_param(Props)` e payload `softVolumes`. `executable` permanece falso.
  **Não existe executor, subprocesso ou chamada de escrita neste módulo.**

Agrupar índices 0/1, 2/3 etc. é uma proposta lógica de edição, sem afirmar que
sejam conectores estéreo físicos. Pares são obtidos do vetor/mapeamento do nó,
nunca da ordem dos IDs de portas. Um canal ímpar remanescente não é pareado
artificialmente. Destinos com serial ausente continuam apenas candidatos.

## GUI

A aba “Volumes • simulação” fica disponível com ou sem `--real`. Mostra 14
sliders com nome/valor em dB, seletor do controle, seletor de destino da prévia,
fator linear, operação e payload. Os fones possuem valores independentes, sem
associação automática a portas. A seleção de destino apenas explora o plano;
não constitui um vínculo persistente ou uma confirmação física.

A aplicação real fica desabilitada, sem callback de escrita. Nenhuma opção de
linha de comando habilita escrita. ALSA, diagnóstico PipeWire, mixer real somente
leitura, simulador, cenas e timers existentes permanecem disponíveis.

Os valores de volume novos são locais à sessão e separados do simulador de oito
entradas. Não são serializados nas cenas anteriores. Erro, desconexão e todo
refresh invalidam destinos e a prévia real; os níveis simulados são preservados.
A consulta real usa o polling PipeWire já existente, sem nova consulta paralela.

## Requisitos de uma futura execução

O plano atual não é autorização nem transação pronta para execução. Será
necessário obter autorização explícita, reler identidade/serial e Props, confirmar
permissões e comportamento de softVolumes e definir como tratar concorrência.
Um vetor completo criado de snapshot antigo pode sobrescrever mudanças externas;
por isso não há executor e a seleção é invalidada em cada atualização. Também
será necessário validar o mapeamento físico e a independência dos fones. Não se
pode converter este plano em volume global via wpctl como substituição automática.

## Testes seguros

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

51 testes descobertos: **45 aprovados, 6 ignorados**, nenhuma falha. Os seis de
GUI precisam de display; Tk não conseguiu acessar `:0`. Validação visual continua
pendente numa sessão gráfica acessível. Novos testes usam fixtures e mocks:
filtragem de destinos, validação conservadora de Props, independência dos pares e
fones, conversão dB/linear, preservação dos outros canais, rejeição de entradas
inválidas, ausência de subprocessos no planejamento e invalidação de destinos.
O teste de widgets verifica a prévia e o botão real desabilitado quando há display.

## Executar

Simulação sem consultas ao hardware:

```bash
cd ~/EVOLINUX
PYTHONPATH=src python3 -m evolinux --simulate
```

Para incluir consultas reais de leitura, com os volumes ainda simulados:

```bash
PYTHONPATH=src python3 -m evolinux --real
```

## Referências oficiais

- [Parâmetros SPA](https://docs.pipewire.org/devel/group__spa__param.html):
  softVolumes, channelVolumes e channelMap.
- [Tipos das propriedades](https://docs.pipewire.org/props-types_8h_source.html):
  tipos de arrays de volumes e mapa.
- [pw-cli](https://docs.pipewire.org/page_man_pw-cli_1.html): enumeração e escrita
  de parâmetros são operações distintas. Nenhum comando set-param foi executado.
