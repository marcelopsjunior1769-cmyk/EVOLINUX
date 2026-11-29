# Etapa 3 — diagnóstico PipeWire somente leitura

Implementação em 27/10/2026 no projeto
`~/EVOLINUX`, versão 0.3.0.

## Implementação

- Novo módulo `src/evolinux/pipewire.py`, sem dependências Python externas.
- Único comando externo: `subprocess.run(['pw-dump'], capture_output=True,
  text=True, timeout=5, check=False)`. Não utiliza shell, monitor permanente,
  streams, criação de objetos ou operações de escrita no servidor.
- Dispositivos associados por `device.vendor.id=0x2708` e
  `device.product.id=0x000a`, com suporte às representações hexadecimal com
  prefixo e decimal. Como alternativa, compara os atributos de placa ALSA com
  as placas identificadas pelo ancestral USB exato no sysfs.
- Associa nós por `device.id`, portas por `node.id` e conexões pelos IDs
  globais das portas. Nomes comerciais não bastam para identificar hardware.
- Contagem de entradas: portas de áudio `out` em `Audio/Source`.
  Contagem de saídas: portas de áudio `in` em `Audio/Sink`.
  Portas explicitamente marcadas como monitor ou controle não entram nessas
  contagens. Todas as portas dos nós associados são exibidas, mesmo sem papel
  de captura/reprodução reconhecido. As quantidades refletem o perfil exposto,
  sem presumir 16 canais nem mudar o perfil para descobrir outros canais.
- Links relacionados à EVO são exibidos com nomes de ambos os extremos, IDs
  globais e estado. Links entre outros dispositivos são excluídos.
- Propriedades e parâmetros completos dos dispositivos e nós, propriedades das
  portas (incluindo aliases e posições de canal), `Format.rate`, `audio.rate`,
  `node.rate` e metadados disponíveis do clock/quantum do grafo.
  `EnumFormat` descreve possibilidades e não é apresentado como taxa atual.
  Propriedades declaradas, formato negociado e clock do grafo têm rótulos
  distintos; nenhum deles é apresentado como medição do clock físico USB.
- Aba **PipeWire** em `--real`, com tabela rolável e resumo de contagens.
  Sem argumentos ou com `--simulate`, não há descoberta PipeWire.
- Consulta independente da thread ALSA. O resultado passa por fila e somente
  a thread Tk altera widgets. Intervalo de 2 segundos após concluir a consulta,
  verificado a cada 100 ms; não há sobreposição de consultas. O fechamento
  cancela os timers; a consulta daemon pendente termina pelo timeout.
- Falhas, JSON inválido, ausência do executável, falta de permissão e timeout
  removem dados anteriores e mostram erro. Ausência de nós associados é
  distinguida de falha de acesso. A leitura ALSA e o mixer simulado permanecem
  preservados; não foram alterados `hardware.py` nem `model.py`.

## Resultado real neste ambiente

A consulta ao sysfs confirmou USB **2708:000a**, caminho
`/sys/devices/pci0000:00/0000:00:14.0/usb2/2-5`, placa ALSA **2**.

A consulta real por `pw-dump`, inclusive pelo novo backend, retornou:

```text
can't connect: Operation not permitted
```

| Informação solicitada | Resultado observado |
| --- | --- |
| Dispositivos PipeWire associados | Não verificáveis: acesso à sessão bloqueado |
| Entradas PipeWire | Quantidade desconhecida |
| Saídas PipeWire | Quantidade desconhecida |
| Conexões existentes | Não verificáveis |
| Frequência de amostragem | Não identificada |

Os campos vazios do snapshot de erro **não significam zero canais ou ausência
real de dispositivos**. Nenhum número das fixtures é resultado da EVO conectada.
Não houve tentativa de contornar o bloqueio, alterar permissões, configurar
serviços ou elevar privilégios. A enumeração real precisa ser validada ao abrir
esta GUI numa sessão já autorizada a consultar o PipeWire do usuário.

Não foram modificados roteamento, volumes, ganhos, clock, firmware ou
configurações ALSA/PipeWire/WirePlumber. Não foram usados sudo, evoctl,
comandos de conexão/desconexão ou interrupção de serviços.

## Testes

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

**37 testes descobertos: 32 aprovados, 5 ignorados, nenhuma falha.**
São 14 testes novos executáveis sem display e um novo teste de widgets.
Os testes anteriores do backend ALSA e do simulador continuam aprovados.

Cobertura nova: identidade USB, correspondência via placa ALSA, múltiplas
interfaces, IDs numéricos/textuais, exclusão por nome apenas, portas e canais,
monitores/controles, conexões de entrada/saída e extremos indisponíveis, formato
negociado versus formatos possíveis, clock global, falhas/timeout/JSON inválido,
comando fixo somente leitura, fila e atualização sem sobreposição, limpeza de
resultados e cancelamento de timers. Todos usam fixtures/mocks, sem comandos
reais de áudio. Os testes reais de widgets foram ignorados porque Tk não
consegue acessar o display `:0`; Xvfb não está instalado. A montagem visual da
nova aba permanece pendente de validação em sessão gráfica acessível.

`PYTHONPATH=src python3 -m evolinux --help` também foi verificado.

## Abrir a GUI

```bash
cd ~/EVOLINUX
PYTHONPATH=src python3 -m evolinux --real
```

Requer sessão gráfica e acesso PipeWire já existente. O aplicativo não instala
pacotes nem altera o sistema para obter esse acesso.

## Referências

- [Manual oficial pw-dump](https://docs.pipewire.org/devel/page_man_pw-dump_1.html):
  snapshot JSON dos dispositivos, nós, portas e demais objetos.
- [Propriedades oficiais PipeWire](https://docs.pipewire.org/group__pw__keys.html):
  identificação, associação de objetos e direções das portas.
