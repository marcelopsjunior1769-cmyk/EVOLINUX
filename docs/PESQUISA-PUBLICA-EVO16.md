# Pesquisa pública — 9 de novembro de 2026

## Evidência e versões

Os resultados brutos estão em `stage12-evidence/`; `manifest.json` registra hashes
SHA-256 dos arquivos recuperados, URLs e blobs quando retornados. Snapshot de
branch é uma versão arquivada, não promessa sobre futuras mudanças da branch.
Falhas de recuperação também foram conservadas. Nenhum fonte externo foi executado.
Os sete hashes SHA-256 e Git blob do ZIP foram conferidos integralmente.

| Fonte e versão examinada | Modelo / ambiente efetivamente relatado | Conclusão aplicável e limite |
| --- | --- | --- |
| [evo16-API-web](https://github.com/djenttleman/evo16-API-web/tree/f01fcf3fb5db8bab090fcf7a75333c70ba023102), app 2.0.2 / API 2.0.0; serviço blob `d9485fbcca963758e527266a5d5e09eb4ca5e2c8`, protocolo blob `99ac023a89b93fdd2c96c2dd67570c7562d7df86` do ZIP | EVO16 `2708:000a`, firmware 1.30 declarado, macOS; SP8 em ADAT para 9–24 | Phantom EU58 CS0/4 bytes, link CS3, DI CS4 bit 1, main EU54 CS18/2 bytes Q8.8. Implementação inspecionada, efeito físico relatado pelo projeto, sem validação independente local. Não transportar canais SP8 para os oito preamps locais. |
| [VALIDATION-v2](https://github.com/djenttleman/evo16-API-web/blob/f01fcf3fb5db8bab090fcf7a75333c70ba023102/docs/VALIDATION-v2.md), blob `fc5c99df2ec2d8ec3edb8fb7df5e345de01f1d41` no ZIP | Testes sem interface; relato posterior do usuário | Testes de API não são validação física. A afirmação de ganho negativo foi retirada. O serviço explicita que o espelhamento de Phantom por link **não foi medido**. |
| [evoctl original](https://github.com/soerenbnoergaard/evoctl), README snapshot arquivado, 2021-05-09 | Capturas EVO8, Linux/JACK; EVO4 citado como alvo | Detach/configuração interrompem JACK; programa não lê parâmetros de volta. Não reutilizar transporte ou estado inicial como estado real. |
| [issue 1](https://github.com/soerenbnoergaard/evoctl/issues/1#issuecomment-2716808798), comentário 2025-03-12; [issue 2](https://github.com/soerenbnoergaard/evoctl/issues/2#issuecomment-3065373478), 2025-07-12 | Autor não testou EVO16; leitura posterior feita em outro driver EVO8 | Adicionar PID não prova compatibilidade. Issue fechada não significa suporte EVO16 concluído. |
| [driver ALSA de Søren](https://github.com/soerenbnoergaard/snd-usb-audio-audient-evo8), README blob `26bc8c17b1557877585c3af018d6c71753c2a404` | Somente EVO8, Linux; firmware não informado | Mixer e leitura por ALSA relatados. Exige substituição de módulo e ignore_ctl_error, com falha conhecida em saídas 3/4. README inspecionado; caminhos raiz mixer.c/LICENSE retornaram 404. Sem incorporação ou execução. |
| [fork letrich/evoctl](https://github.com/letrich/evoctl/tree/9b7b61ba2be663e75c358fec3ae21175d9f6dd7e), helper blob `afbea469a53b39746562fd19f9d1298f3524048e`, ledger blob `5dcd9f61a2fb16091225a9fd8ba690e0cb646ba4` | EVO8 `2708:0007`, bcdDevice 014c, Linux 7.0.0-38-generic; binário Windows EVO 4.4.0 usado para análise | Relata reprodução/captura ALSA contínua durante controles via helper ligado à interface DFU 3. Helper só aceita PID EVO8 e oferece transferências genéricas inclusive OUT; não serve como barreira somente leitura do EvoLinux. Sem teste EVO16. |
| [audient-evo-python](https://github.com/felixbeuermann/audient-evo-python), README snapshot arquivado, 2026-09-05 | Autor possui EVO8; EVO4/EVO16 não testados | Declara detach. Exemplo atribui PID 0008 à EVO16, em conflito com 000a local; não copiar descoberta por esse PID. |
| [linux-audient-evo-mixer](https://github.com/AtomicLiquid/linux-audient-evo-mixer), README snapshot arquivado | EVO8 Linux/ALSA/PipeWire declarado; firmware não informado | Usa controles Mic/EVO8 e vetores de saídas via ALSA. Poll de knob é relato do projeto, não teste EVO16. Os controles locais têm outra estrutura. |
| [evo4-linux-control](https://github.com/SleepyRemedy/evo4-linux-control), README snapshot arquivado | EVO4 `2708:0006`, Linux; firmware não informado | Controles ALSA de saída/ganho e ausência de Phantom na enumeração relatados. Isso não demonstra impossibilidade de USB nem ausência de Phantom em todo kernel. |
| [Linux mixer_evo.c](https://github.com/torvalds/linux/blob/7475ea8b58616b33c04afb976cf0fbaad9dd63fb/sound/usb/mixer_evo.c), Linux 7.4-rc2, blob `c327b82c8d2d60fe6b9a8ad0ddae764b4422d85c` | Código de produção consultado; tabela efetiva EVO4, não teste nosso | Expõe Phantom por ALSA para EVO4 e usa snd_usb_ctl_msg dentro do driver. Não há perfil EVO16 nessa tabela. Não assumir que atualizar kernel resolve a EVO16. |
| [ALSA UCM EVO4](https://github.com/alsa-project/alsa-ucm-conf/blob/master/ucm2/USB-Audio/Audient/Audient-EVO4-HiFi-0006.conf), blob `f8827f40fde711f67174281f19169a01d3b16a4a` | EVO4, configuração Linux; sem teste local | Separa PCM físico e loopback. O caminho inicialmente procurado EVO4.conf não existia; a árvore forneceu o nome correto. Layout não é transferível para EVO16. |
| [ALSA issue 816](https://github.com/alsa-project/alsa-ucm-conf/issues/816), snapshot arquivado em 2026-11-09 | Usuário EVO8, semanas de uso relatadas; firmware não informado | Divisão em fontes mono e pares estéreo via loopback PipeWire. Configuração de usuário, não validação EVO16 nem protocolo de roteamento interno. |

## Documentação primária

[Audient: entradas](https://docs.audient.com/evo16/input-controls-smartgain/), manual
EVO16 consultado em 2026-11-09, sem versão de firmware especificada: pares adjacentes,
Phantom por entrada e Instrument apenas 1–2; Instrument e Phantom são incompatíveis.
Documentação funcional oficial, sem mapa USB publicado nessa página.

[Audient: mixer/roteamento](https://docs.audient.com/evo16/evo-mixer-routing/), mesma
data e modelo: Main/Cue/ALT/DAW THRU são rotas distintas. DAW THRU ignora mixer e
controle de volume do destino e não é oferecido a fones. O volume main não
comprova controle individual de oito saídas. Não foi alterada nenhuma rota.

[PipeWire Loopback](https://docs.pipewire.org/page_module_loopback.html), documentação
1.6.11 consultada em 2026-11-09: permite sinks virtuais e remapeamento ordenado
de canais; o exemplo usa target.object e stream.dont-remix. Não testa EVO16,
não programa sua matriz e não prova correspondência AUX/jack. Não instalamos
configuração nem criamos streams. É um caminho futuro para separar canais host,
depois de confirmar destinos e obter autorização para áudio/rotas.

## Transporte Linux e divergências

[usbfs devio.c Linux v6.12](https://github.com/torvalds/linux/blob/v6.12/drivers/usb/core/devio.c)
foi inspecionado: check_ctrlrecip encaminha destinatário interface a checkintf,
que tenta claimintf quando o processo não a possui. Com snd-usb-audio dono da
interface, acesso class/interface não é um bypass livre por endpoint zero.
Isso explica a limitação dos transportes PyUSB que fazem detach; inferência
do código, coerente com o relato EVO8 do fork. Não se mudou destinatário nem
se tentou claim/detach aqui. O kernel instalado localmente não foi substituído.

Há duas alternativas de arquitetura para pesquisa posterior: acrescentar
controles delimitados ao próprio ALSA, ou usar bridge de kernel somente leitura.
A cópia local antiga `EVOLINUX-0.3.1/kernel/evo16_readonly.c` já contém uma bridge
sem claim/bind; inspeção estática mostrou que sua allowlist **não permite** main
EU54 nem EU58 CS3/4. Ela não foi alterada, compilada ou carregada. Portanto não
é transporte pronto para a proposta desta etapa. O helper genérico EVO8 do fork
também não o é. Concorrência entre controles e áudio precisa de validação local.

Diferenças que impedem copiar mapas:

- EVO16 macOS: Instrument CS4 bit 1; ledger EVO8 Windows/Linux: bit 0 Instrument,
  bit 1 seleção Smartgain. Preservar flags e manter perfis por modelo/firmware.
- EVO8 usa 0x3c como mixer 10×4; fonte EVO16 relata GET_MEM em 0x3c para medidores.
  Descritores locais também apresentam mixer; não resolvemos essa divergência
  por varredura e não implementamos medidores ou matriz a partir desse relato.
- Phantom, ganho e DI de SP8 não equivalem a preamps locais adicionais.
- bcdDevice 0130 da coleta não comprova por si só firmware 1.30 igual ao do autor.
- Helper macOS não confere wLenDone: resposta curta pode aparentar zeros.
  O codec local exige comprimento efetivo exato e conserva erro como desconhecido.

## Licenças e incorporação

Implementação Python nova escrita localmente a partir dos campos do protocolo;
nenhum serviço, helper, instalador ou setter externo foi importado/executado.
MIT do evo16-API-web está preservada em `stage12-evidence/LICENSE-evo16-API-web.txt`
por atribuição à referência. MIT permite adaptação com aviso e licença mantidos.
Fork letrich tem MIT no repositório, mas **evo_raw.c declara GPL-2.0+**: a licença
por arquivo prevalece numa futura incorporação. Linux mixer_evo.c é GPL-2.0 e
devio.c GPL-2.0+; analisados, não incorporados ao backend Python.
UCM tem BSD-3-Clause (texto recuperado), com preservação de avisos exigida se copiado.
Biblioteca felix declara BSD-3-Clause no README; projetos AtomicLiquid/SleepyRemedy
e evoctl foram usados como relatos/documentação, sem copiar seus fontes; licença
de cada arquivo deve ser conferida antes de qualquer incorporação futura.
Os manuais Audient e PipeWire foram resumidos e vinculados, sem reutilizar código
ou imagens. Falta de LICENSE em um caminho não concede permissão de reutilização.

## Resultado local

`terminal-analysis.json` interpreta offline a coleta de 03:48:44Z: USB 2708:000a,
configuração 1, placa correlacionada, ALSA e PipeWire sem erros registrados.
São 24 portas playback AUX e 48 controles Analogue 5 Volume (24×6 e 24×4 valores).
Índices e vetores permanecem separados. Isso não confirma rota, nível dos jacks,
48 V, nem atomicidade entre fontes. Valores PipeWire são estado de software
histórico e não leitura de volume main USB.

`read-proposal.json` contém 19 candidatos IN/GET_CUR, interface 0, timeout 1000 ms:
main uma vez; Phantom e link de cada entrada 1–8; Instrument apenas 1–2.
Planos não executáveis. Decoder rejeita comprimentos incorretos; erros não viram
OFF/zero. Flags conservam os bytes originais. Nenhum cálculo de dB prova silêncio
físico; decoded_candidate é evidência histórica, não controle local validado.

Uma futura preparação deve confirmar identidade/configuração/interface antes e
depois, transporte sem detach, comprimento efetivo e estados de ambos os canais
do par. Comparação com painel/aplicativo oficial precisa capturar valor anterior
e posterior, origem, horário e firmware confirmado. Para escrever Phantom ainda
faltam estado de link/Instrument, equipamento conectado, entrada exata, plano de
restauração e autorização específica. Oito saídas exigem evidência separada de
rota e nível; o endereço main não resolve essa prioridade sozinho.

## Implementação posterior — etapa 13

A limitação de transporte registrada acima foi tratada pela adaptação da bridge
local 0.3.1, sem incorporar o helper genérico de terceiros. A versão atual está
em `kernel/evo16_readonly.c`, com ABI 2 e allowlist reduzida às 19 consultas
acima; não habilita todos os endereços aceitos pela bridge antiga. Compilação e
testes offline concluídos; módulo não carregado e protocolo ainda sem leitura
local validada. Ver [LEITURA-REAL-EVO16.md](LEITURA-REAL-EVO16.md) para dependência,
comando implementado e limites de coexistência com snd-usb-audio. Essa preparação
não muda o grau de evidência pública nem confirma efeitos físicos.
