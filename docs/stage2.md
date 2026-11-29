# Etapa 2 — detecção e ALSA somente leitura

Implementação e validação em 27/10/2026, projeto
`~/EVOLINUX`, versão 0.2.0.

## Componentes

- `hardware.py`: detecção de `2708:000a` pelos atributos sysfs, associação da
  placa pelo ancestral USB, snapshots e backend ctypes para libasound.
- Abertura ALSA com `SND_CTL_READONLY=4`. Nenhuma função de escrita, lock,
  alteração de volume, ganho, firmware ou configuração é disponibilizada.
- Leitura de nomes, numid, tipos, vetores completos de valores e rótulos de
  enumerações; boolean, integer, integer64, bytes e IEC958 suportados.
- GUI: aba ALSA com tabela rolável, indicador textual e colorido, atualização
  automática em thread separada a cada dois segundos e passagem por fila ao Tk.
- Falhas removem valores antigos. Identidade USB/placa é conferida antes e depois
  da leitura, descartando resultados quando há mudança detectada. Essa conferência
  não garante detectar desconexão e reconexão na mesma porta entre duas consultas.
- O simulador, cenas JSON e controles locais foram preservados. A opção
  `--simulate`, também padrão, não inicia consultas ao hardware.

## Observação real neste ambiente

Detecção bem-sucedida: `2708:000a`, caminho
`/sys/devices/pci0000:00/0000:00:14.0/usb2/2-5`, placa ALSA **2**.
O índice é apenas o observado nesta sessão; não é fixado no código.

O arquivo do kernel `/proc/asound/card2/usbmixer` identificou 54 registros:

| Nome reportado pelo kernel | Registros | Posições por registro |
| --- | ---: | ---: |
| Phase Inverter Control | 1 | 16 |
| Input Gain Control | 1 | 16 |
| Audient Clock Selector Clock Source | 1 | 1 |
| Audient Internal Clock Validity | 1 | 1 |
| Audient Optical1 Clock Validity | 1 | 1 |
| Audient Optical2 Clock Validity | 1 | 1 |
| Analogue 5 Volume | 48 | 6 nos índices 0–23; 4 nos índices 24–47 |

[Metadados coletados](alsa-metadata-stage2.txt). Esses dados descrevem os
controles do driver e suas faixas, **não os valores atuais**. Não validam
correspondência entre posições ALSA e entradas físicas.

A chamada real ao novo backend retornou `ENOENT` ao abrir `hw:2`. O diretório
`/dev/snd` não existe neste ambiente de execução, embora sysfs e procfs exponham
os metadados do host. Portanto, não foi possível coletar ou confirmar valores
atuais dos controles físicos. A GUI apresenta a conexão USB e o erro ALSA, sem
preencher a tabela com dados sintéticos. A leitura física permanece pendente de
validação numa sessão com acesso existente a `/dev/snd/controlC2`.

Nenhum comando USB de escrita foi enviado, nenhum volume ou ganho foi alterado,
nenhum firmware foi acessado, e não foram usados sudo, evoctl ou mudanças no
sistema. As consultas reais se limitaram a arquivos sysfs/procfs e à tentativa de
abertura ALSA somente leitura.

## Testes

Comando:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Resultado: **22 testes descobertos; 18 passaram; 4 ignorados** por falta de display
Tk (`couldn't connect to display :0`). Xvfb não está instalado. Nenhum teste
automatizado exige hardware: filesystem temporário e libasound simulada isolam
as verificações de detecção, desconexão, valores, tipos, erros, fechamento de
recursos e abertura readonly. Dois testes da fila/thread rodam sem display.
Os cinco testes anteriores do simulador continuam passando.

Os quatro testes de widgets implementados aguardam uma sessão gráfica, incluindo
indicador de conexão, valores na tabela, desconexão, erros e preservação da GUI
simulada. `python3 -m evolinux --help` também foi executado com sucesso.

## Iniciar

```bash
cd ~/EVOLINUX
PYTHONPATH=src python3 -m evolinux --real
```

Para manter exclusivamente a simulação, use `--simulate`.

## Referências técnicas

- [ALSA Control Interface](https://www.alsa-project.org/alsa-doc/alsa-lib/group___control.html):
  abertura readonly, listagem, informação e leitura de controles.
- [ABI sysfs USB do kernel](https://github.com/torvalds/linux/blob/master/Documentation/ABI/testing/sysfs-bus-usb):
  atributos `idVendor` e `idProduct`.
