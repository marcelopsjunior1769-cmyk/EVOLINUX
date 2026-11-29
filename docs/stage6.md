# Etapa 6 — 24 volumes individuais, somente offline

Implementada em 27/10/2026 a partir de `pipewire-volumes-reais.txt`.
Nenhuma consulta ou alteração real de áudio foi executada nesta etapa.

## Identificação capturada

- USB declarado `2708:000a`, ALSA `EVO16`, stream `playback`, classe `Audio/Sink`.
- Nó `alsa_output.usb-Audient_Audient_EVO16-00.pro-output-0`, perfil `pro-output-0`.
- Na sessão capturada: nó 63, object.serial 131, device.id 62, caminho hw:2,0.
  Esses números não são identidades persistentes nem serial USB de fábrica.
- `channelMap`: exatamente AUX0…AUX23, IDs SPA 4096…4119, na mesma ordem
  de `audio.position`; 24 entradas em cada vetor.

| Posição lógica | channelVolumes capturado | softVolumes capturado |
| --- | --- | --- |
| AUX0 | 0,778683 | 1,000000 |
| AUX1 | 0,346710 | 1,000000 |
| AUX2…AUX5 | 0,000000 | 1,000000 |
| AUX6 | 0,000042 | 1,000000 |
| AUX7…AUX23 | 0,000000 | 1,000000 |

Não há comprovação de associação de AUX0/AUX1 às saídas físicas 1/2.
Os 12 pares são agrupamentos lógicos consecutivos: AUX0/AUX1 até AUX22/AUX23.

## Implementação

`channel_volumes.py` lê o formato textual capturado, incluindo vírgula decimal.
Separa Props de PropInfo e exige os três arrays no mesmo objeto Props.
Rejeita identidade incompleta/incompatível, mapas fora da ordem, IDs SPA
inconsistentes, vetores truncados, duplicações e volumes inválidos.
A validação usa os metadados capturados; não autentica o hardware conectado.

A aba **24 canais • captura offline**, em ambos os modos, carrega o diagnóstico
local automaticamente quando disponível na árvore do projeto, ou permite abrir
um arquivo capturado. Mostra os valores capturados, nunca os apresenta como
leitura ao vivo. Uma captura inválida limpa os dados e o plano anterior.

Escolha par 1…12 e vetor `channel_volumes` (padrão, referente a channelVolumes)
ou `soft_volumes` (softVolumes). **Simular −3 dB no par** multiplica apenas os dois
valores selecionados por 10^(−3/20), aproximadamente 0,7079457844. A prévia
sempre parte da captura original, sem acumular reduções. AUX0/AUX1 no vetor
channelVolumes passam aproximadamente a 0,5512653472 e 0,2454518829.
Não se aplica piso positivo; zeros permanecem zeros.

Decimal preserva exatamente os números representados no arquivo; os outros
22 valores mantêm inclusive seus objetos originais e representação decimal.
O outro vetor também permanece intacto. A captura textual tem seis casas e
não permite reconstruir bits float32 omitidos pela ferramenta original.
A garantia offline refere-se aos valores capturados, não a bits desconhecidos.

A comparação tem 24 linhas e pode verificar um Capture posterior fornecido
por código; rejeita divergências em qualquer um dos dois vetores, identidade
ou mapa. O plano guarda o snapshot completo antes/depois, imutável. A restauração
retorna o snapshot original somente se o estado posterior corresponder ao
esperado; contexto textual diferente também bloqueia restauração automática.
O botão **Restaurar simulação** só opera em memória. Uma restauração real futura
precisa de comparação estruturada das propriedades extras e uma nova política
para float32; não há executor, comando de escrita ou restauração real nesta etapa.

O planejador absoluto da etapa 5 continua separado desta simulação relativa;
foi endurecido para também preservar zeros selecionados. Nenhum botão real
possui callback de escrita, e ambos continuam desabilitados.

## Investigação do PipeWire

A [API SPA oficial](https://docs.pipewire.org/props_8h_source.html) define
channelVolumes e softVolumes como arrays, com um volume linear por canal.
A [implementação oficial audioconvert](https://github.com/PipeWire/pipewire/blob/master/spa/plugins/audioconvert/audioconvert.c)
aceita ambos os arrays no processamento de Props e os condiciona a lock_volumes.
Portanto o protocolo e essa implementação admitem valores independentes;
não se trata apenas de um controle escalar global.

Há uma ressalva decisiva: nessa implementação, receber softVolumes ativa
have_soft_volume, enquanto receber somente channelVolumes o desativa.
Não se pode concluir que escrever apenas um vetor mantenha o processamento
ou a amplitude efetiva dos outros canais. A versão instalada e o encadeamento
ALSA/adaptador precisam de confirmação antes de escolher o vetor de escrita.
O código upstream consultado não prova o comportamento da versão local.

Na captura, Props aparece `rw`, a permissão do nó inclui escrita e
`channelmix.lock-volumes` é false. Isso é evidência favorável, sem demonstrar
que uma alteração é aceita, persiste ou afeta somente o par desejado.
A [documentação do channel mixer](https://docs.pipewire.org/page_man_pipewire-props_7.html)
explica volume por software sobre o layout original e o bloqueio de mudanças
por channelmix.lock-volumes. A correspondência com conectores permanece desconhecida.

## Validação

Comando: `PYTHONPATH=src python3 -m unittest discover -s tests -v`.
Resultado: **60 testes descobertos, 53 aprovados, 7 ignorados, zero falhas**.
Os sete testes que exigem janela Tk foram ignorados por display inacessível.
Não foi instalado Xvfb nem alterada a configuração gráfica.
Log completo: `stage6-tests.txt`.

Os testes novos percorrem os 12 pares nos dois vetores, tanto com a captura real
quanto com valores sintéticos heterogêneos; verificam preservação exata dos
22 canais, zeros, redução relativa, outro vetor intacto, comparação, restauração,
rejeição de alterações concorrentes, identidade, mapa e entradas malformadas.
Os handlers novos da GUI também são exercitados com widgets mockados sem display.
Testes de planejamento bloqueiam subprocess.run. Os testes preexistentes usam
fixtures/mocks; nenhum teste requer a interface real.

## Condições para um primeiro teste real — NÃO EXECUTADO

1. Autorização expressa do usuário para um par lógico e uma operação delimitada.
2. Nova captura completa de identidade, Props, mapa e permissões na sessão alvo;
   vincular o nó à EVO por USB/sysfs, não apenas pelo nome, índice ALSA ou ID antigo.
3. Validar versão local do PipeWire e semântica do adaptador para decidir qual
   vetor alterar sem mudar o modo de processamento dos outros 22 canais.
4. Identificar o destino físico do par por evidência independente; AUX0/AUX1
   continuam sem correspondência presumida. Não mudar roteamento para descobri-la
   dentro deste teste de volume.
5. Aprovar plano concreto antes/depois e backup completo com precisão adequada;
   comparar imediatamente antes de escrever, abortando se houver concorrência,
   reconexão, mudança de perfil, mapa, identidade ou volume.
6. Implementar e revisar separadamente transporte de escrita mínimo, verificação
   posterior e restauração condicionada ao estado esperado; definir política de
   float32 para valores selecionados, sem tolerância que oculte mudança nos demais.
   PipeWire não oferece aqui uma transação compare-and-swap comprovada: o risco
   de escritores concorrentes exige coordenação, não apenas snapshots.
7. Preparar observação controlada do efeito de áudio em todos os canais relevantes,
   pois leitura posterior numérica sozinha não comprova independência audível.

Até essas condições serem cumpridas, controle e restauração reais permanecem
bloqueados. Nenhum primeiro teste real foi realizado.
