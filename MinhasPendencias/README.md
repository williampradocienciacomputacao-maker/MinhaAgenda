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

## Responsáveis e indicadores
- Saudação no cabeçalho com o nome associado à conta autenticada; o nome é obtido do e-mail cadastrado, com aliases conhecidos.
- Cada atividade pode ser direcionada a William, Renato, Ageu, Ryan ou Heloisa e filtrada por responsável na lista de atividades.
- O fechamento grava a duração entre início e término. Ocorrências acima de 25 minutos entram nos indicadores.
- Tela de indicadores com MTTR e MTBF por equipamento e mês. O MTBF automático usa os intervalos entre o término de uma ocorrência e o início da seguinte; no fechamento mensal, horas reais de produção podem ser informadas para recalcular o MTBF.
- Os fechamentos mensais são sincronizados com a coleção Firestore `indicadores_mensais`; as regras do Firestore precisam autorizar leitura e gravação nessa coleção para que a sincronização seja concluída.

## Relatórios
- Filtros opcionais por máquina, período e matrícula/nome do manutentor.
- Exportação de todos os registros em PDF, planilha Excel (.xlsx) e CSV.
- Botão **Abrir pasta de relatórios**, que tenta abrir diretamente a pasta pública de relatórios no gerenciador de arquivos do Android.
- Os relatórios incluem status, máquina, atividade, datas e horários, até três manutentores, peças utilizadas e pendências.
- No Android 10 ou superior, os arquivos são publicados pelo MediaStore diretamente em **Downloads/MinhasPendencias_Relatorios**, sem depender do acesso restrito a Android/data. Em versões anteriores, é usada a pasta pública Downloads.
- A exportação individual e a exportação conjunta (PDF + Excel + CSV) exibem confirmação com os nomes dos arquivos salvos.

## Compilação
O workflow **Gerar APK Minhas Pendências** compila o APK no GitHub Actions. O arquivo é publicado como artefato `Minhas-Pendencias-APK`.
