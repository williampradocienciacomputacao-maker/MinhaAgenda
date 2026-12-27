# Minhas Pendências — Manutenção UOM Denso

Aplicativo Android independente, em pasta própria, sem alterar o código da Minha Agenda.

## Recursos
- Cadastro de máquina, data, horário e atividade.
- Armazenamento local em SQLite.
- Lista de atividades em aberto.
- Confirmação de conclusão com data/hora do registro.
- Registro opcional de uma ou mais pendências (separadas por linhas).
- Histórico de tarefas concluídas com os dados originais e as pendências.
- Ação para abrir o aplicativo de e-mail com destinatário fixo `william.prado.s8d@sa.denso.com` e mensagem preenchida. O usuário revisa e envia pelo próprio cliente de e-mail.

## Compilação
O workflow **Gerar APK Minhas Pendências** compila o APK no GitHub Actions. O arquivo é publicado como artefato `Minhas-Pendencias-APK`.


Build: versão inicial enviada ao repositório; workflow dedicado configurado para compilar o APK em pushes desta pasta.
