# Revisão da etapa 13 — 9 de novembro de 2026

Revisão estática do módulo C, UAPI, cliente Python, codecs e comando read-controls.
Arquivo de origem: evolinux-etapa13-revisao.tar.gz.
SHA-256: 275d6ab7a52342c1d09683c472a53a94eefd02bbad75f46fbd9d125006c96769.

## Erro corrigido

hardware.detect_devices resolve o link USB para /sys/devices/.../1-5.
O cliente procurava a interface em /sys/devices/.../1-5:1.0, como irmã do
dispositivo. Nessa árvore a interface é filha: .../1-5/1-5:1.0.
O resultado seria FileNotFoundError antes de abrir a bridge, seguido de 19
estados desconhecidos, mesmo com a EVO conectada. O defeito foi reproduzido
em uma árvore sysfs temporária usando o cliente original.

identity agora resolve o caminho recebido e procura a interface como filha.
Foram acrescentados cinco testes: detecção real na árvore temporária, alias
sysfs, coleta com 19 respostas simuladas, interface incompatível e interface
ausente. Nenhuma resposta simulada é evidência do equipamento.

## Verificação do transporte

- A única transferência USB explícita do módulo usa IN/class/interface (0xa1),
  GET_CUR (1), interface 0, configuração 1 e timeout 1000 ms.
- A allowlist admite main EU54 CS18 canal 0/2 bytes; Phantom e link EU58 CS0/3
  canais 0–7/4 bytes; Instrument EU58 CS4 canais 0–1/4 bytes.
- A própria função C evo16_validate_request foi extraída sem alterações para
  um harness sem USB. Passaram 33.554.432 combinações de unidade/seletor/canal
  com comprimentos 2/4; exatamente 19 foram aceitas. Também foram verificadas
  faixas de comprimento, request, interface, configuração e campos inválidos.
- ABI conferida entre C e Python: 4124 bytes, data no offset 28, ioctl 0xd01ce602.
- Inicialização registra apenas o miscdevice; não envia consultas USB.
  A transferência preserva referências de dispositivo/interface e emparelha PM.
  Não há caminho OUT, setters, claim, detach, reset ou troca explícita de configuração.
- O .ko enviado informa vermagic 7.0.0-42-generic, coincidente com uname informado.
  Não foi carregado nem recompilado neste ambiente, que não tem headers desse kernel.
- Main usa Q8.8 signed; Phantom/link exigem booleanos de quatro bytes; respostas
  curtas/erros continuam desconhecidas. Main não prova oito volumes físicos.

Consulta de referência para revisar o uso de PM e referências USB:
https://github.com/torvalds/linux/blob/v6.8/drivers/usb/core/driver.c
https://github.com/torvalds/linux/blob/v6.8/drivers/usb/core/devio.c
https://github.com/torvalds/linux/blob/v6.8/drivers/usb/core/usb.c
Isso sustenta a revisão das APIs, não constitui teste no kernel/USB do usuário.

## Testes e limites

- 11 testes específicos de transporte/identidade passaram após a correção.
- Suíte disponível no pacote: 146 testes executados, 132 passaram e 14 ignorados
  (13 gráficos por ausência de display, um dependente de captura ausente).
- test_backend.py, com 11 testes, não pôde ser coletado porque usa arquivos
  comparacao-volume-OV1oP1/antes.txt e depois.txt fora dos diretórios enviados.
- Também faltou coleta-terminal-20261109-004844.json. A tentativa original da
  suíte completa apresentou dois erros por arquivos ausentes. Não foram criadas
  capturas fictícias para fazer esses testes passar.
- A lista de permissões foi testada em processo comum, não dentro do kernel.
  Carregamento, PM/desconexão real, continuidade de áudio e significado físico
  das respostas ainda dependem de teste na EVO16 do usuário.

## Aplicação e próximo passo

O corretor modifica somente o caminho sysfs no cliente, acrescenta os testes e
este registro, e anexa uma nota à continuidade. Faz backup das versões locais
substituídas e recusa substituir fontes diferentes da revisão. Não carrega
módulos, não usa sudo, não envia USB nem reproduz áudio.

Depois de aplicar e passar os testes, o teste manual delimitado está em
LEITURA-REAL-EVO16.md: recompilar localmente, carregar a bridge e usar
read-controls. Se insmod falhar, preservar o erro; não forçar carregamento.
Não manter uma versão antiga da bridge carregada nem trocar módulos durante
uma leitura. O comando não instala inicialização automática. Ao terminar,
sudo rmmod evo16_readonly retira apenas esta bridge, quando ela não está em uso.

O cliente pode terminar normalmente e produzir JSON com todos os estados
unknown: criação do arquivo não significa sucesso das leituras. Examinar errors,
state, received_hex e actual_length. A primeira coleta será confrontada com os
estados observados no painel. Nenhum controle de escrita ou reprodução foi liberado.
