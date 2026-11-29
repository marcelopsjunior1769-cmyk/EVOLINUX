# Etapa 14 — Phantom na GUI

A aba **Phantom • leitura** mostra as oito entradas analógicas, com estados do
Phantom, vínculo e Instrument (somente 1/2), além dos bytes recebidos. Os números
são entradas analógicas, sem associação a AUX ou saídas traseiras.

## Abrir a captura já produzida

Na raiz do projeto, sem sudo:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m evolinux --phantom-capture "$PWD/leitura-phantom3-20261109-223748.json"
```

Também é possível usar **Importar leitura JSON**. A captura mencionada mostra
3 ligada e 4 desligada no instante do teste. O operador informou ter desligado a
3 depois. Importar o arquivo não atualiza o estado nem consulta conexão atual.

O arquivo precisa ser uma coleta integral do comando `read-controls`; os trechos
colados no chat e a fixture de observações não são substitutos desse JSON.

## Consulta pontual

No modo `--real`, **Consultar agora • somente leitura** usa o cliente existente
em uma thread, somente após clique. Não há consulta automática, sudo, instalação
de módulo, mudança de permissão, detach, reset, escrita USB ou reprodução.
O nó `/dev/evo16-readonly` continua root/0600: uma GUI comum poderá não ter acesso.
Nesse caso faça a coleta pelo procedimento de terminal já validado e importe o
arquivo. Não execute toda a GUI como root para contornar essa limitação.

A origem distingue arquivo histórico de consulta direta pontual, com data e fuso.
Nenhuma das duas promete monitoramento contínuo. A consulta remove valores
anteriores enquanto espera; falhas são desconhecido, nunca OFF presumido. Uma
consulta atrasada não pode substituir uma importação feita posteriormente.

## Validação e limites

Importação limitada a 2 MiB, com rejeição de chaves JSON duplicadas, datas sem fuso
e formato errado. Os estados são decodificados novamente a partir dos bytes,
comprimentos efetivos e endereços. Divergência do booleano salvo, erro de transporte,
leitura duplicada, ausente, curta ou identidade inválida produz desconhecido.

As observações de 09/11/2026 estão transcritas em
`tests/fixtures/phantom-manual-20261109.json`, com procedência explícita:

| Situação relatada | Entrada 3 | Entrada 4 |
|---|---|---|
| Ambas ligadas manualmente | 01000000 | 01000000 |
| Somente 4 desligada manualmente | 01000000 | 00000000 |

Isso sustenta a leitura distinta de 3/4 no equipamento testado. Não valida escrita,
medição elétrica de 48 V, Instrument, vínculo ou todas as outras entradas. Os
arquivos JSON integrais desses testes não foram recebidos neste ambiente. Os
envelopes utilizados nos testes automatizados são sintéticos, rotulados como tal.

Nenhuma flag global `locally_verified` foi promovida. A bridge ABI2, seus 19
endereços permitidos e os bloqueios de escrita/reprodução permanecem intactos.
Ligar/desligar Phantom pela GUI continua indisponível. A próxima implementação
de escrita precisa ser separadamente preparada e testada; não é autorizada por
uma importação ou por este resultado de leitura.

## Verificação desta mudança

163 testes disponíveis executados: 145 passaram, 18 ignorados (17 gráficos
sem display, um por coleta ausente). O módulo test_backend.py contém 11 testes
não coletados por depender de antes.txt/depois.txt fora do arquivo enviado.
A conferência visual precisa ser feita na máquina do usuário. Não se enviou
USB deste ambiente. O atualizador executa os testes de Phantom e transporte
com respostas simuladas; nenhuma consulta de hardware faz parte da instalação.
