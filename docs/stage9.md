# Etapa 9 — preparação offline da identificação física

Preparado em 28/10/2026. **Nenhum teste físico, reprodução ou alteração real
foi executado.** AUX0 é apenas o primeiro candidato para a saída analógica 1.
Nenhuma associação física foi estabelecida. As etapas 2–8, código, testes e
capturas locais foram examinados. Os controles anteriores permanecem disponíveis.

## Investigação documental

Fontes oficiais consultadas em 28/10/2026:

- [EVO Mixer and Routing](https://docs.audient.com/evo16/evo-mixer-routing/).
- [Downloads do fabricante](https://audient.com/products/audio-interfaces/evo-16/downloads/).
- [Manual V2.4, páginas impressas 56–57](https://d9w4fhj63j193.cloudfront.net/EVO/EVO%2016/EVO%2016%20Manual%20V2.4%20%28Web%29.pdf).
- [Atribuição dos fones](https://support.audient.com/hc/en-us/articles/12879121150356-How-do-I-assign-the-headphone-outputs-on-my-EVO-16).

| Fonte de roteamento | Significado | Implicação para o ensaio |
|---|---|---|
| Main Mix | Mix principal do mixer EVO | Pode combinar fontes e alimentar vários destinos; presença de sinal não prova conexão exclusiva |
| Cue A, B, C, D | Quatro mixes independentes | Podem alimentar linhas, digitais ou fones; a seleção atual precisa ser registrada |
| DAW THRU | Saída do computador diretamente ao destino selecionado | Desvia mixer e controle de volume; não selecionar automaticamente |
| ALT | Main Mix condicionado à seleção ALT | Registrar estado para interpretar ausência/presença |

O manual V2.4 informa trims próprios dos Cues, não afetados pelo controle de
volume de hardware, e a indisponibilidade de DAW THRU nos fones. O exemplo do
manual associa DAW 1+2 à linha 1+2 **quando esse par está em DAW THRU**; não
estabelece a configuração atual nem comprova a equivalência PipeWire AUX0 → jack 1.
A Audient documenta que os fones podem compartilhar Main Mix ou receber Cues
diferentes e ter níveis independentes. Portanto, não são uma referência fixa.

### É possível consultar a matriz sem escrita?

**Não foi identificado um método validado neste projeto para ler integralmente
a seleção atual Main/Cue/THRU por saída sem escrita. Isso não prova impossibilidade.**

- O backend ALSA existente abre somente READONLY e pode consultar controles
  legíveis. A captura `stage8-evidence/alsa-usbmixer.txt` contém unidades 60/61
  com vetores 24×6/24×4 e nomes repetidos “Analogue 5 Volume”. São metadados,
  não valores atuais nem uma decodificação dos seletores de roteamento.
- A captura PipeWire registra mapa/vetores e as abas de diagnóstico podem ler
  nós/portas/links. Isso descreve o grafo do computador, não a matriz interna.
- O System Panel oficial apresenta a matriz visualmente e permite modificá-la.
  A documentação consultada não define API Linux pública somente de leitura,
  endereços GET de seletores ou garantia de que abrir o aplicativo oficial
  preserve o dispositivo. A documentação também descreve configurações do
  aplicativo assumindo o controle ao conectar o computador. **Não abrir nem
  reconectar o aplicativo oficial como se fosse uma sonda comprovadamente passiva.**
- Uma fotografia preexistente ou exportação preexistente pode ajudar, mas deve
  ter identidade, data e contexto; pode estar desatualizada. Não carregar presets,
  armazenar standalone state ou alterar seleção para investigar.
- Não foram feitos comandos USB, consultas proprietárias nem execução de evoctl.
  O estado atual da matriz continua **DESCONHECIDO**. Investigação adicional de
  leitura passiva e revalidação do estado são pré-condições de um teste futuro.

## Artefatos e assistente

A aba **Identificar saídas • offline** existe no modo padrão e no modo de leitura.
Permite checklist, escolha de qualquer jack 1–8/candidato AUX0–23, registro de
resultados, confirmação documental explícita e exportação JSON com data UTC,
origem, contexto, medição, isolamento e repetição. Padrão: jack 1, AUX0,
origem simulada, resultado inconclusivo; nada confirmado.

Dados simulados são rotulados SIMULADOS mesmo após confirmação. Observações
manuais são relatos externos, não medições feitas pelo aplicativo. A confirmação
é restrita ao contexto documentado, não comprova exclusividade universal e não
alimenta automaticamente `OutputController`. Registros ficam em memória até a
exportação; exportar antes de fechar. Mapeamentos reais continuam desconhecidos
no controlador; seus executores continuam bloqueados inclusive com autorização.

Arquivo preparado: `stage9/aux0-candidato-m60.wav`, PCM24 little endian,
48 kHz, 24 canais, 1 segundo, seno de 1 kHz com pico no máximo −60 dBFS,
fade linear de 10 ms nas extremidades. Só a primeira posição contém sinal;
as outras 23 são zero digital. Metadados, ordem candidata e SHA-256 estão no
arquivo `.wav.json`. A quantização fica ligeiramente abaixo do pico nominal.
**O WAV não contém vínculo PipeWire nem informação de conector. Não abrir em
player nesta etapa.** O assistente permite gerar outra cópia local, sem tocar áudio.
A taxa do arquivo não modifica a taxa da interface; qualquer incompatibilidade
com o estado real exige parar e revisar, sem mudar clock ou taxa automaticamente.

`stage9/isolamento.csv` prepara as 192 combinações AUX × jack, todas NÃO MEDIDAS.
A primeira sessão proposta se limita a AUX0/jack 1. A planilha não autoriza as
outras combinações nem inicia sequências. Nenhum resultado físico foi inventado.

## Equipamentos

- Cabo de linha balanceado TRS–TRS e identificação inequívoca do jack traseiro 1.
- Preferencialmente analisador de áudio com entrada balanceada de alta impedância
  e resolução para sinais de poucos milivolts a 1 kHz; ou osciloscópio com medição
  diferencial apropriada. Um multímetro comum pode não ter banda/resolução útil.
- Alternativa: entrada **de linha** de interface de captura, preferencialmente
  independente, com medição de espectro/RMS, resolução e headroom conhecidos;
  sem normalização, AGC ou retorno aos outputs. Não usar entrada de microfone XLR.
- Em retorno à própria EVO: Phantom comprovadamente desligado e monitoração
  direta **e por software** desativadas para evitar realimentação. A mesma regra
  vale para qualquer equipamento com Phantom. Se for necessário modificar esses
  estados, interromper e pedir autorização específica; o assistente não modifica.
- Não usar caixas, amplificadores ou fones como detectores iniciais. Não confundir
  TRS balanceado mono de linha com TRS estéreo dos fones. Ao medir linha, medir
  diferencialmente tip/ring; não curto-circuitar ring à terra com ponta inadequada.

## Procedimento proposto — somente após autorização expressa futura

1. Delimitar autorização para uma reprodução de até 1 segundo, AUX0 candidato,
   jack 1, instrumento e destino explícitos. Se forem necessárias conexões de
   software temporárias, autorizar sua criação e remoção separadamente. Esta
   implementação não possui transporte de reprodução nem criação de links.
2. Registrar identidade USB e sessão PipeWire frescas, perfil, ordem completa dos
   canais, taxa, links e todos os estados conhecidos do DSP/matriz. Não reutilizar
   ID 63/placa 2 da captura antiga. Matriz inacessível/ambígua: parar. Não selecionar
   DAW THRU nem alterar Main/Cue, volumes, ganhos, clock, firmware ou Phantom.
3. Confirmar fisicamente monitores, amplificadores e fones **desconectados de
   todos os destinos possíveis**, incluindo caminhos digitais para sistemas de
   reprodução. O checklist começa vazio; marcações simuladas não valem no futuro.
4. Na alternativa de captura, confirmar Phantom desligado na entrada e ausência
   de monitoração direta, software, talkback ou qualquer caminho de retorno dessa
   entrada às saídas. Se não for possível assegurar isso sem alterar a matriz,
   usar instrumento independente ou interromper.
5. Com fonte parada, conectar somente o medidor à linha 1. Registrar ruído basal,
   banda, unidade, limite de detecção, identificação do instrumento e do cabo.
   Não ajustar ganhos/volumes para melhorar a leitura. Sem sensibilidade suficiente,
   resultado inconclusivo; não aumentar automaticamente amplitude.
6. Antes de autorizar transporte futuro, provar envio das 24 posições na ordem
   validada, sem remix/downmix, normalização, repetição, troca de sink ou outras
   fontes concorrentes. A existência do WAV não satisfaz essa prova. Preparar
   parada imediata; reprodução deverá terminar sozinha em um segundo.
7. Somente com todas as condições verificadas e autorização expressa, um executor
   futuro revisado poderá emitir uma única vez. Medir 1 kHz no jack 1 comparando
   ao basal. Presença é observação inicial; ausência pode ser mute, atenuação,
   matriz ou limite instrumental e não elimina AUX0.
8. Parar a fonte antes de mover cabos. Registrar leitura, identidade, contexto,
   ruído, espectro, repetição e evidências, inclusive resultados inconclusivos.
   Conferir estado final e remover apenas links temporários especificamente
   autorizados. Não restaurar matriz/volumes automaticamente.
9. Após aprovação separada, testar isolamento em ambos os sentidos: AUX0 com
   medição dos jacks 2–8 e AUX1–23 individualmente com medição do jack 1. Cada
   candidato futuro deve preservar 23 canais silenciosos; este estágio gera só
   o WAV de AUX0. Usar a planilha para cada medida, incluindo ruído/limite. Não
   declarar “isolado” se outros caminhos não foram medidos. Fones e ópticas ficam
   desconhecidos e exigem instrumentos e sessões próprias.
10. Repetir sob o mesmo perfil/taxa/matriz e confirmar manualmente cada associação
    somente com evidência de repetibilidade e isolamento. Duplicação de sinal é
    possível e deve ser registrada. Mudança de configuração exige nova validação.
    Nenhuma confirmação documental desta etapa libera escrita ou controle real.

## Validação e execução

Baseline reproduzida: 84 descobertos, **75 aprovados e 9 ignorados** (display).
Resultado final: **97 descobertos, 87 aprovados, 10 ignorados, zero falhas**,
detalhado em `stage9-tests.txt`. Testes cobrem segurança, retorno,
proveniência, confirmação por registro, bloqueios, arquivo WAV e preservação dos
outros 23 canais; callbacks também são exercitados sem display. Testes visuais Tk
são ignorados explicitamente sem display; não foi possível validar a janela aqui.

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m evolinux
```

Selecionar **Identificar saídas • offline**. O modo padrão não consulta hardware.
Nenhum áudio real foi reproduzido; nenhum volume, ganho, roteamento, firmware,
clock ou Phantom foi alterado. Não se usou sudo nem evoctl. Autorização expressa
futura é necessária antes de qualquer reprodução ou alteração real; fornecê-la
não habilita executores nesta versão.
