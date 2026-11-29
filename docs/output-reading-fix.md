# Correção da leitura da aba Saídas

Verificação em 28/10/2026.

## Diagnóstico e alterações

A aba mostrava `PW: não confirmado` incondicionalmente, mesmo com uma captura atual validada. Ao falhar uma consulta, descartava o detalhe do estado e mostrava `Sem conexão atual`. Isso misturava disponibilidade da leitura, presença da interface e confirmação de conectores físicos.

A descoberta já usava o ID obtido no snapshot, e não um ID fixo 63. Foi mantida a descoberta por Device → Node (IDs USB ou cartão ALSA), com reconhecimento adicional do nome específico da EVO quando o dump não fornece esses vínculos. A seleção considera os sinks da EVO identificados pelo snapshot; múltiplos sinks são tratados como ambíguos, sem adivinhar. O perfil e a identidade completos continuam validados antes de aceitar vetores. Perfis incompatíveis não são apresentados como leituras válidas.

Agora os estados são:

- **EVO 16 desconectada**: consulta PipeWire bem-sucedida sem Device ou Node da EVO. Significa ausente nesse snapshot; não é uma medição independente da conexão USB.
- **PipeWire inacessível**: falha na consulta ao grafo; presença da EVO indeterminada. O erro original fica visível.
- **EVO conectada ao PipeWire / mapeamento físico NÃO CONFIRMADO**: leitura atual validada de `channelVolumes`, `softVolumes` e `channelMap`. A ausência de associação AUX → conector não bloqueia essa leitura.
- **EVO observada / leitura indisponível**: há evidência da interface no snapshot, mas falta sink único, identidade válida, perfil compatível ou acesso aos parâmetros. Esse caso não vira “desconectada”.

Cada atualização invalida a prévia e remove valores antigos. A interface atualiza os oito indicadores e o status global; a tabela apresenta todos os 24 canais lógicos e os dois vetores consultados, com ID e serial da sessão. Os oito faders permanecem simulações independentes (vínculos opcionais inicialmente desligados). Nenhum valor lógico é atribuído automaticamente a uma saída física.

## Evidência e limitação do ambiente

Consulta somente leitura `probe()` executada neste ambiente:

```
pw-dump: can't connect: Operation not permitted
```

Portanto, **não foi possível confirmar uma conexão atual ou consultar volumes atuais**. Essa restrição não demonstra que a EVO esteja desconectada. Não é possível afirmar que ela seja a causa do comportamento na sessão Ubuntu do usuário sem consultar aquela sessão.

Os testes usam `docs/pipewire-volumes-reais.txt`, captura histórica existente no projeto, e dados sintéticos explicitamente usados como fixtures. Na captura histórica: nó 63, serial 131, `channelMap` AUX0…AUX23, `channelVolumes` AUX0 = 0,778683; AUX1 = 0,346710; AUX6 = 0,000042; demais = 0. Todos os 24 `softVolumes` = 1,000000. **Não são valores atuais nem comprovam correspondência física.** O teste também substitui o ID por 909 para verificar descoberta dinâmica.

## Testes seguros

```
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Resultado: 81 testes, sem falhas, 8 ignorados por indisponibilidade de display Tk. Os novos testes de estado e de apresentação gráfica com mocks executaram sem display. Incluem falha de acesso, ausência da EVO, leitura validada com mapeamento desconhecido, leitura inválida/negada com presença observada e identificação dinâmica. Os testes existentes preservam independência dos oito controles e bloqueio de escrita. Não foi possível testar visualmente a janela neste ambiente; `xvfb-run` não está instalado.

## Repetir no Ubuntu

Na pasta do projeto, em um terminal da sessão gráfica do usuário que executa o PipeWire:

```
PYTHONPATH=src python3 -m evolinux --real
```

Abra **Saídas** e clique em **Ler valores atuais (somente leitura)**. A tabela deve mostrar os vetores da sessão e seu ID dinâmico, ou o motivo específico da indisponibilidade. Mesmo após leitura válida, o mapeamento físico continuará explicitamente não confirmado. Não use sudo.

Nenhuma alteração de volume real, roteamento, ganho físico, firmware, clock, USB ou configuração do sistema foi executada. `evoctl` não foi executado.
