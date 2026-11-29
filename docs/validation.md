# Validação — 27/10/2026

- `pwd`: `~/EVOLINUX`.
- `ls`: executou com sucesso; inicialmente nenhum arquivo não oculto.
- `python3 --version`: Python 3.12.3.
- Importação de Tkinter: Tk 8.6.
- `PYTHONPATH=src python3 -m unittest discover -s tests -v`: 7 testes,
  5 passaram, 2 de GUI ignorados por impossibilidade de conexão ao display `:0`.
- Xvfb não está disponível neste ambiente. A renderização visual e os callbacks
  reais de widgets ainda precisam ser validados em uma sessão gráfica.

Cobertura executada: ganho e limites, panorama estéreo, master, mute/solo,
pausa, amplitudes limitadas, persistência de nomes/fase/ganho, rejeição de cenas
inválidas e preservação do estado quando a validação falha.

Os testes de GUI estão implementados para executar quando houver display:
inicialização, escala de ganho, pausa, master, reset, ciclo de cena e erros.

Nenhum teste acessou hardware. Nenhum comando USB foi enviado e nenhum firmware
foi lido ou modificado.

## Etapa 2

A validação acima corresponde à versão 0.1 exclusivamente simulada. Para os
resultados da versão 0.2, consultas reais e limitações atuais, veja
[Etapa 2](stage2.md): 18 testes passaram e 4 testes de GUI foram ignorados.
