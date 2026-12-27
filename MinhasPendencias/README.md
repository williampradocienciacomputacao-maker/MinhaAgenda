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
- Filtros opcionais por máquina, período e matrícula/nome do manutentor.
- Exportação de todos os registros em PDF, planilha compatível com Excel (.xls) e CSV.
- Os relatórios incluem status, máquina, atividade, datas e horários, até três manutentores, peças utilizadas e pendências.
- No Android, os arquivos são gravados na pasta Documents/MinhasPendencias_Relatorios do armazenamento externo específico do aplicativo. Em outros ambientes, são gravados na pasta Documents dentro dos dados do aplicativo.

## Compilação
O workflow **Gerar APK Minhas Pendências** compila o APK no GitHub Actions. O arquivo é publicado como artefato `Minhas-Pendencias-APK`.
