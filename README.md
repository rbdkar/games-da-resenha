# Games da Resenha — proposta de site

Abra index.html com conexão à internet. As imagens oficiais são servidas pelo YouTube, com fallback. Os números são referências públicas de dezembro de 2026, não dados ao vivo. A seção de Reels foi temporariamente substituída por mais vídeos, enquanto os links e capas individuais dos Reels não foram confirmados. A versão publicada pelo workflow usa dados da API do YouTube. A versão local permanece como prévia estática. Não publique como site oficial sem autorização do criador.

Redes oficiais fornecidas para o projeto: Instagram, Discord e playlist Spotify.

## Atualização automática

1. Ative YouTube Data API v3 em um projeto Google Cloud próprio.
2. No GitHub, em Settings > Secrets and variables > Actions, crie o secret de repositório `YOUTUBE_API_KEY`. Nunca publique a chave no código.
3. Em Settings > Pages > Source, selecione GitHub Actions.
4. Em Actions, abra "Publicar site e atualizar YouTube" e clique em Run workflow (branch main).

O workflow executa a cada seis horas, na alteração da main e manualmente. Consulta o canal @GamesDaResenhaa, percorre todos os uploads, ordena os vídeos públicos incorporáveis por visualizações e publica os três primeiros e os quatro seguintes. Exclui lives e Shorts; se a playlist convencional não estiver disponível, inclui apenas vídeos de duração superior a três minutos (vídeos normais curtos podem ficar de fora). Os contadores mostram somente dados do YouTube e as visualizações dos cards são arredondadas. Uma falha da API interrompe a nova publicação, preservando a anterior. Dados da API expiram em 29 dias se não houver nova publicação. O agendamento do GitHub pode ser desativado após 60 dias de inatividade do repositório público.

