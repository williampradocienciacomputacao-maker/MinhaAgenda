# Minhas Pendências — Manutenção UOM Denso

Aplicativo Android independente, em pasta própria, sem alterar o código da Minha Agenda.

## Recursos
- Cadastro de máquina, data, horário e atividade.
- Armazenamento local em SQLite, com migração automática dos campos de fechamento.
- Lista de atividades em aberto.
- Fechamento com data e hora de início (DD/MM/AAAA e HH:MM) e registro automático do término.
- Identificação de até três manutentores, com matrícula e nome.
- Registro de peças utilizadas, com código e descrição (uma peça por linha).
- Registro opcional de pendências e histórico de tarefas concluídas.
- Mensagem “Segurança em Primeiro lugar” na tela principal.
- Ação para abrir o aplicativo de e-mail com destinatário fixo; o usuário revisa e envia pelo próprio cliente de e-mail.

## Relatórios
A exportação em TXT, Excel e PDF não foi incluída nesta versão porque não foi possível validar com segurança a gravação dos três formatos no armazenamento Android. Conforme solicitado, o recurso de relatórios foi desconsiderado nesta atualização.

## Compilação
O workflow **Gerar APK Minhas Pendências** compila o APK no GitHub Actions. O arquivo é publicado como artefato `Minhas-Pendencias-APK`.
