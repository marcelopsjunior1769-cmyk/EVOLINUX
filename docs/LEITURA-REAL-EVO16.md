# Primeira leitura dos controles internos — etapa 13

O comando `read-controls` executa somente os 19 GET_CUR IN da proposta da etapa
12. Não há libusb nem tentativa de ocupar a interface AudioControl pelo usbfs.
Ele usa a bridge em `kernel/evo16_readonly.c`, adaptada da cópia local 0.3.1.
A bridge não é um driver de interface: registra apenas um miscdevice e envia
consultas pelo usbcore ao dispositivo já configurado. Assim, `snd-usb-audio`
permanece ligado; nenhum driver é desassociado e nenhuma interface é reivindicada.
Isso permite coexistência por arquitetura, mas continuidade de áudio e respostas
EVO16 ainda exigem validação local. A bridge serializa seus próprios clientes,
não participa do mutex de controles do ALSA. A coleta não é atômica.

O módulo limita também clientes root à allowlist: EU54 CS18 canal 0/2 bytes;
EU58 CS0 e CS3 canais 0–7/4 bytes; CS4 canais 0–1/4 bytes. A versão
`2-route34` acrescenta EU51 CS6 canais 2 e 3/1 byte para
[`./ler-rota-3-4`](TESTE-SAIDAS.md#confirmação-de-daw-thru-nas-saídas-34-pelo-ubuntu-studio). Interface 0,
configuração 1, GET_CUR, timeout 1000 ms. Não aceita RANGE, mixer, ganho, OUT,
reset ou comandos genéricos. ABI 2 incompatível com o helper antigo: não usar
um módulo da versão 0.3.1. O bcdDevice observado é conferido pelo kernel;
não é tratado como versão de firmware comprovada. Referências USB, lock do
dispositivo e runtime PM protegem o período da transferência/desconexão.

## Dependência e execução manual

Foram preparados fonte, header UAPI, Makefile e módulo `.ko`, compilado para
`7.0.0-42-generic`. **Nada foi carregado ou instalado automaticamente.**
O nó `/dev/evo16-readonly` só existe depois do carregamento manual e tem modo
0600, proprietário root. O acesso usa sudo; não exige chmod, regra udev ou
mudança de grupo. Execute no terminal normal:

```bash
cd ~/EVOLINUX
make -C kernel
sudo insmod "$PWD/kernel/evo16_readonly.ko"
sudo env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/src" python3 -m evolinux.backend read-controls --output "$PWD/leitura-controles-$(date +%Y%m%d-%H%M%S).json"
```

`make` usa os headers do kernel em execução (`/lib/modules/$(uname -r)/build`).
Se o kernel mudar, recompilar antes de carregar. Se `insmod` for recusado por
assinatura/Secure Boot ou faltar headers, interromper e guardar o erro; o cliente
não resolve essa dependência sozinho. Não desativar proteções nem descarregar
`snd-usb-audio`. Se já houver uma bridge carregada, conferir sua origem/ABI antes
de prosseguir, sem substituir módulos durante a leitura.

O JSON será de root, mas legível normalmente conforme umask. A saída recusa
sobrescrita. Sem módulo/permissão/dispositivo, ainda registra 19 estados unknown
com as causas. Até 19 segundos de timeout USB, além de PM e acesso sysfs.
Para retirar somente esta bridge depois da coleta, opcionalmente:

```bash
sudo rmmod evo16_readonly
```

## Interpretação

Cada leitura guarda horário, consulta, bytes hexadecimais, comprimento efetivo,
valor candidato e erro. Erro, timeout, resposta curta, booleano inválido ou mudança
de identidade resultam em `state: unknown`, `value: null`. Bytes recebidos são
preservados mesmo se a validação posterior falhar. Identidade sysfs, descritores,
configuração e interface são conferidos antes/depois; mudança ao final invalida
todos os valores. Não há cache de valores nem preenchimento com zeros.

`decoded_candidate` significa que bytes reais foram decodificados segundo a
referência pública. A classificação do Main usa também o perfil USB do ensaio
com o painel físico descrito abaixo. Main usa dB Q8.8 signed; não é um controle independente das oito saídas e seu piso não
prova silêncio. Instrument conserva flags brutas e interpreta o bit 1 da referência
EVO16. Link é lido em ambos os canais de cada par; nenhum espelhamento de Phantom
é inferido. Nenhuma escrita ou reprodução foi habilitada.

Próximo passo: enviar o JSON desta execução e comparar as leituras com os estados
visíveis no painel/app oficial, registrando horário e firmware confirmado. A
validação de leitura precede qualquer proposta de escrita. Mapeamento físico de
saídas, matriz e Cue permanece pendente.

## Validação automatizada de leitura

Com a bridge ABI 2 conhecida carregada e acessível, execute no diretório do
projeto. O nó da bridge usa modo 0600, então normalmente é preciso autorizar
a execução no terminal do host.

```bash
sudo env PYTHONPATH="$PWD/src" python3 -B -m evolinux.validate_readonly \
  --reference leitura-controles-20261109-215234.json \
  --output "validacao-evo16-$(date +%Y%m%d-%H%M%S).json"
```

A referência precisa conter respostas válidas para as 19 consultas da lista
fechada. A suíte compara a configuração, o bcdDevice, os descritores e o
serial quando disponível antes das consultas. O modo real usa duas passagens
sequenciais pelo dispositivo misc da bridge e registra as respostas brutas e
os resultados por controle. O relatório distingue igualdade, diferença
persistente em relação à referência, variação entre passagens e leituras
inconclusivas. Uma diferença pode refletir o estado atual de um controle.
Uma coincidência de bytes confirma a repetibilidade observada. Associar os
valores decodificados a estados físicos requer observação independente no
painel. Sem serial, a comparação histórica identifica o perfil USB, com
identidade sysfs conferida durante as passagens reais.

Para comparar coletas existentes, use `--capture` uma vez por arquivo. Esse
modo apenas lê os arquivos. Sem `--output`, a saída JSON vai para stdout.
Códigos de saída: 0 para igualdade ao longo da coleta, 1 para diferenças ou
variação e 2 para bloqueio, erro ou resultado inconclusivo.

### Resultado de 21/11/2026

A [coleta real](../validacao-evo16-20261121-183804.json) tem duas passagens
sequenciais às 18:38:10 (UTC−3), com a mesma identidade sysfs.
O perfil USB (2708:000a, configuração 1, bcdDevice 0130 e descritores)
coincide com as seis coletas ABI2 de 09/11. O serial está ausente.
As 38 respostas foram decodificadas novamente a partir dos bytes.
As duas passagens coincidem nos 19 controles e com a referência
`leitura-controles-20261109-215234.json`. Houve zero leituras inconclusivas.

| Controle | Duas passagens | Comparação com as seis coletas de 09/11 |
| --- | --- | --- |
| Main | `0080` (−128 na escala Q8.8) | Cinco coletas iguais. `leitura-speaker5-20261109-220850.json` leu `0090` (−112 na escala Q8.8). |
| Phantom 3 | `00000000` | `01000000` nas três coletas Phantom. |
| Phantom 4 | `00000000` | `01000000` nas coletas Phantom 221529 e 223213. |
| Phantom 1–2 e 5–8, Vínculo 1–8 e Instrument 1–2 | `00000000` | Os 16 controles coincidem em todas as coletas. |

As observações manuais de 09/11 sustentam a interpretação separada de
Phantom 3/4 com o vínculo desligado. Para Vínculo, Instrument e as demais
entradas Phantom, a repetibilidade observada cobre o estado zero.
A sequência Speaker 0 → 3 → 0 de 11/11 já mostrou correlação reversível
com `0080 → 9a89 → 0080` e cobre dois patamares. O valor Q8.8 ainda
carece de calibração física.

Para ampliar a validação de Main, manter Speaker selecionado e registrar
visor, Alt, Dim, Cut e rota. Usar o painel físico para medir três patamares
distintos fora do piso, três leituras por patamar e retorno ao inicial.
Escolher uma sequência de atenuação com margem disponível. Para verificar
independência das saídas, identificar cada conector com sinal baixo e medição
externa, mantendo a rota fixa durante cada ensaio. Se o painel oferecer ajuste
específico para o destino, variar um de cada vez e medir em paralelo o
conector alvo e os demais. Controles, rotas e níveis de software continuam
com suas classificações atuais. Toda consulta USB da suíte permanece IN.

### Ensaio interativo Main (Speaker)

No terminal do host, com a bridge ABI2 já carregada e o nó disponível:

```bash
sudo env PYTHONPATH="$PWD/src" python3 -B -m evolinux.validate_main \
  --output "validacao-main-$(date +%Y%m%d-%H%M%S).json"
```

O teste pede quatro observações do visor na ordem A → B → C → A. B e C são
sucessivamente menores. Após cada confirmação, faz três GET_CUR de Main e
registra os bytes, o comprimento, a posição informada e a interpretação.
Enter vazio encerra o teste e preserva as observações já coletadas. Os códigos
de saída são 0 para correlação, 1 para divergência e 2 para inconclusivo.
O código `0080` corresponde à palavra little-endian `0x8000` da referência de
silêncio de um coeficiente de mixer da fase 2. No Main, ele é tratado como
possível piso ou silêncio. Uma sequência correlacionada verifica a ordem dos
níveis e o retorno do código inicial. A medição do ganho físico requer uma
observação externa. O ensaio usa exclusivamente leitura USB da bridge.

### Main confirmado por correlação com o painel físico

O [ensaio de 21/11/2026](../validacao-main-20261121-190152.json) registrou
12 respostas completas de dois bytes, três idênticas por patamar, com
escrita USB e reprodução desabilitadas.

| Etapa | Visor Speaker | Bytes | dB decodificados em Q8.8 |
| --- | ---: | --- | ---: |
| A | 30 | `cdcc` | −51,19921875 |
| B | 20 | `00c0` | −64 |
| C | 10 | `00a0` | −96 |
| Retorno a A | 30 | `cdcc` | −51,19921875 |

A ordem dos valores seguiu o painel e o código inicial voltou. Isso confirma
a leitura do nível Main (Speaker) para USB 2708:000a, configuração 1,
bcdDevice 0130 e descritores iguais aos do ensaio. A confirmação cobre a
consulta GET_CUR IN `a1 / 01 / 1200 / 3600 / 2`. A calibração do ganho
elétrico e a interpretação física de `0080` continuam pendentes.

### Próximo ensaio de saídas independentes

1. Identificar e registrar cada conector físico e seu destino lógico. Para
   verificar volumes independentes, escolher um destino que tenha ajuste
   próprio no painel. Registrar a rota, a seleção Speaker/Alt, Dim, Cut,
   frequência e perfil USB antes da observação.
2. Manter a rota fixa durante cada série. Usar um sinal de referência de
   nível baixo com medição externa, registrando o nível no conector alvo e
   nos demais. A coleta USB não inicia reprodução nem altera a rota.
3. Variar somente o controle do destino escolhido pelo painel. Registrar os
   quatro patamares A → B → C → A, fazer três coletas `read-controls` por patamar, cada uma em um arquivo
   distinto, e registrar as medidas externas e os bytes Main. Repetir
   separadamente para os outros destinos com ajuste próprio.
4. Para cada série, guardar o relatório USB, horários, valores do painel,
   identificação dos conectores, medidas e unidades, e o limiar de variação
   do instrumento. Uma mudança reproduzível apenas no alvo, com retorno ao
   nível inicial dentro da tolerância e estabilidade nos demais, sustenta
   independência naquele cenário. Uma rota indefinida, sinal abaixo do
   limiar ou ajustes simultâneos tornam a série inconclusiva.

Main serve como referência de comparação durante a série. A bridge continua
com as 19 consultas IN da ABI2 e escritas USB bloqueadas. Um endereço de leitura
por saída requer evidência própria antes de ser incluído na lista da bridge.
