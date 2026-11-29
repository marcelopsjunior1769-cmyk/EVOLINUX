# Origem e recuperação — 27/10/2026

A pasta EVOLINUX estava sem fontes visíveis. As pastas reservadas `.git`,
`.agents`, `.codex` e `.aws` foram preservadas sem alterações.

Em `../evolinux-0.3.1-transferencia-ge1WwVAl/` foram encontrados quatro trechos
base64 de uma transferência anunciada como 20 partes, além de um backup
incompleto do terceiro trecho. Não é possível restaurar o repositório completo
com esse material. Os arquivos originais foram preservados.

A decodificação local das quatro partes e a descompressão dos objetos completos
no início do pack permitiram consultar README, histórico e contribuição.
Esses textos foram copiados para esta pasta com sufixo `-recuperado.md` como
referência histórica. Seus comandos e componentes descrevem o projeto anterior,
e não os arquivos disponíveis nesta implementação.

A implementação atual foi escrita nesta pasta a partir dessas informações e
da solicitação de GUI simulada. Nenhum backend anterior foi restaurado ou
executado. A versão 0.1.0 identifica esta nova base de GUI; não afirma recuperar
ou substituir a versão histórica 0.3.1.

A referência histórica distingue 16 posições FU11 de canais físicos e registra
matrizes 24×6/24×4 com mapeamento pendente. Por isso, a GUI apresenta somente
um mixer de demonstração explicitamente identificado, sem afirmar equivalência
com controles ou amplitudes da interface real.
