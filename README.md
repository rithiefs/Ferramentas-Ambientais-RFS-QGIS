# Ferramentas Ambientais — plugin para QGIS

Versão 1.21.10 • Paraná

Abra **Complementos → Ferramentas Ambientais** ou clique no brasão da barra de ferramentas. Ambos abrem diretamente o mesmo menu de dez funções.

## Edição compacta do Paraná

As bases nacionais do CNUC e das UCs federais contêm apenas os registros usados pelos filtros originais. A versão 1.21.6 permanece indicada para quem retirava esses filtros manualmente para trabalhar com outros estados. Os nomes dos arquivos e os identificadores dos registros do Paraná foram mantidos. Posições antigas sem dados ficam reservadas no Shapefile para compatibilidade com filtros por FID. Não compacte ou edite as bases internas. Exporte para outro arquivo se precisar editar.

## Correção da separação de desflorestamento em APP

A cada separação, a ferramenta procura a saída pelo caminho de Desflorestamento_APP.shp na pasta da origem. Se a camada foi retirada do painel, o arquivo existente pode ser reaberto sem sobrescrever os registros anteriores. Eventos pendentes de uma origem removida são ignorados. Confira as feições de operações interrompidas na versão anterior antes de repetir a digitalização.

## Seleção múltipla

Marque as caixas ao lado dos municípios ou UCs e clique em **Adicionar**. A pesquisa preserva os itens marcados. **Marcar resultados** acrescenta os itens visíveis. **Selecionar todos** inclui a lista inteira, mesmo durante uma pesquisa. **Limpar seleção** apaga as marcações sem excluir camadas.

Os municípios selecionados ficam em uma camada filtrada pelo código IBGE. Uma nova seleção oculta as camadas municipais anteriores do complemento. Elas podem ser reativadas no painel Camadas.

Para adicionar as 114 UCs da lista local padrão, escolha **Bases locais do Paraná**, limpe eventuais marcações de outras fontes e clique em **Selecionar todas**. As UCs são filtradas por registro nos arquivos desta edição e ficam separadas por fonte. A seleção de UCs locais pode ocultar as bases anteriores do catálogo para evitar sobreposição. **Várias camadas** permite escolher fontes inteiras, inclusive serviços online, independentemente das marcações individuais. **Todas as UCs locais** usa as cinco bases sem duplicidades conhecidas. Marcar todas as fontes online e locais simultaneamente pode sobrepor cadastros e exige internet.

## Municípios do Paraná

No brasão, escolha **Municípios do Paraná**. Pesquise por nome ou código IBGE e selecione **Ver município**. **Adicionar camada** preserva a escala atual. **Ver Paraná** enquadra o estado. A camada tem contorno amarelo (#ffff00) de 0,5 mm, preenchimento transparente e nomes automáticos na escala em que couberem. **Identificar no mapa** mostra o município e o código ao clicar. Repita a consulta com outros cliques. Esc ou botão direito retorna à navegação.

Fonte local — IBGE, Malha Municipal 2024, SIRGAS 2000, Paraná. Os limites refletem a edição de 2024.
https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2024/UFs/PR/PR_Municipios_2024.zip

## Camadas independentes e limite do Paraná

Use a lista única para selecionar um conjunto ou uma camada individual. A marca de seleção identifica a escolha atual. A indicação de uso mostra se a camada já está no projeto e se está oculta. Arraste as divisórias no cabeçalho para ajustar as larguras. Clique em **Aplicar ao projeto**. Cada camada é inserida diretamente no painel Camadas. Selecionar novamente uma fonte já carregada reaproveita a camada. Ao aplicar o catálogo, as entradas reconhecidas do antigo grupo do plugin são movidas para o nível principal. Os demais itens permanecem onde estavam.

Para atualizar os embargos, acione **Embargos IBAMA — Paraná**. Uma camada temporária antiga reconhecida será ocultada e renomeada após o carregamento bem-sucedido. Versões exportadas pelo usuário não são alteradas. O serviço GeoPR/IAT é consultado por UF e a geometria é limitada à malha estadual do IBGE em SIRGAS 2000 (EPSG:4674). Apenas interseções com área positiva são exibidas. O campo Area_ha continua informando a área original, que pode diferir da área exibida após recorte. A malha de referência pode divergir de levantamentos de maior precisão nas divisas.

Fonte do limite incluído no pacote — IBGE, Malha Municipal 2024, Paraná, arquivo PR_UF_2024.zip
https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2024/UFs/PR/PR_UF_2024.zip

## Como consultar as unidades

Abra o brasão e escolha **Áreas protegidas e territórios**. O modo local é o padrão. Use **Aplicar ao projeto** para exibir as bases do modo escolhido. A pesquisa filtra a lista e a cópia para planilha. Selecione uma linha e clique em **Ver no mapa** para aproximar e destacar a geometria temporariamente. O traço indica que o município não está informado na coluna consultada.

Em projetos da versão 1.20, aplicar o modo local oculta a camada integral do CNUC reconhecida no grupo e mantém as camadas originais no projeto. Camadas externas, cópias renomeadas e filtros personalizados podem exigir revisão manual. Se algum serviço falhar, verifique as camadas visíveis antes de prosseguir. Ao trocar de modo, camadas ocultas ainda podem ser escolhidas no processamento de APP.

## Critério de revisão

Os 145 registros locais do recorte do Paraná resultam em 114 na visualização padrão. A base CNUC incluída tem 32 registros no estado. O filtro por ID em catalog.py reserva 17 correspondências para o IAT estadual, 13 para a base federal de 2022 e uma para o ICMBio. Preserva a APA Iguaçu (ID 300271). A revisão considerou categoria, esfera, nome e localização. Foram tratadas como correspondências prováveis as representações do Parque Serra da Esperança e do Parque Salto São Francisco da Esperança, e da RPPN Fazenda Figueira e da RPPN Salto Morato, com forte coincidência espacial. Confira diferenças de nomes e limites no modo CNUC local. A APA estadual e a federal de Guaraqueçaba permanecem separadas.

A lista de IDs vale para os arquivos desta edição. Reavalie-a ao substituir os dados. Os modos online separam os serviços por fonte e não fazem reconciliação individual de cadastros remotos. Para uso em fiscalização, confira vigência, ato e limites na fonte oficial. O polígono municipal de Guarapuava consta como esquemático na base fornecida.


## Funções

- **Desflorestamento**: camada poligonal Shapefile, contorno vermelho de 0,5 mm sem preenchimento, campos `id`, `area` (hectares) e `Perimetro` (metros). Rotula com `'Área ' || "area" || ' ha'` e separa partes dentro/fora da camada poligonal **APP**, quando encontrada no projeto.
- **Área do imóvel**: camada poligonal com contorno amarelo, área em hectares e perímetro em metros.
- **Rio**: camada linear azul; comprimento calculado em metros. No Shapefile o campo é `Compriment`, com alias `Comprimento` no QGIS.
- **Nascente**: camada de ponto com marcador verde-água.
- **APP - Buffer**: cria buffers para as camadas selecionadas, com distância por camada, modo geral ou lado direito/esquerdo para linhas; dissolve e salva `APP.shp` em EPSG:31982.
- **Áreas Embargadas IAT (WMS)**: visualização online do serviço de áreas autuadas/embargadas do IAT.
- **Embargos IBAMA — Paraná**: consulta e baixa os registros públicos da camada espelhada no GeoPR/IAT para uma camada vetorial temporária.
- **Áreas protegidas e territórios** permite escolher arquivos locais, serviços temáticos, fontes complementares, territórios tradicionais ou CNUC para conferência.

As camadas de digitalização são criadas em **EPSG:31982**; medidas são arredondadas a duas casas. O campo `id` fica em branco para preenchimento manual.

## Abrangência e limitações das bases

- As camadas remotas requerem internet e dependem da disponibilidade dos provedores. Os complementos locais estão incluídos no pacote do plugin e podem ser consultados sem internet; representam os arquivos fornecidos, podem estar desatualizados e podem se sobrepor às camadas remotas.
- O CNUC online é um serviço do MMA reproduzido pela ANEEL e contém o campo `uf`, usado para filtrar `PR`. Pode haver diferenças de atualização entre essa cópia e as bases do IAT; consulte `ANO_ANEEL` nos atributos e compare os registros.
- O serviço municipal remoto do catálogo do IAT cobre **Curitiba**; o arquivo municipal enviado contém uma UC de **Guarapuava**. Essas fontes não constituem, juntas, um inventário garantidamente completo de todos os municípios do Paraná.
- As camadas de quilombolas, terras indígenas e faxinais são fontes distintas. A camada de faxinais representa somente essa categoria e não equivale à camada completa de todos os Povos e Comunidades Tradicionais (PCT) cadastrados no SICAR. Não foi possível confirmar um serviço vetorial público único para todos os segmentos PCT; por isso, a ferramenta não afirma cobrir integralmente todos os territórios tradicionais.
- A camada estadual do IAT indica que as delimitações das UCs podem estar em fases diferentes de georreferenciamento e qualidade; consulte o atributo de situação e o IAT quando necessário.
- A base federal de dezembro de 2022 inclui as 18 unidades com abrangência no Paraná. As geometrias continuam integrais, inclusive quando ultrapassam a divisa.

## Acesso e autoria

Após a instalação, use o botão com o brasão na barra do QGIS para abrir as funções. Cada opção do menu tem um ícone próprio. O menu inclui **Autor e sugestões**.

- **Autor:** Rithie Ferreira dos Santos
- **Sugestões:** [ambiental.rithie@gmail.com](mailto:ambiental.rithie@gmail.com)

## Instalação

1. No QGIS, abra **Complementos → Gerenciar e instalar complementos → Instalar a partir de ZIP**.
2. Selecione o ZIP do plugin e ative **Ferramentas Ambientais**.
3. Use o botão com o brasão na barra de ferramentas.

Compatível com QGIS 3.22 ou superior.

## Créditos e condições das bases geográficas

As bases geográficas incluídas no plugin são de terceiros e mantêm os termos definidos por suas fontes. A licença GPL-2.0-or-later aplica-se ao código do plugin, não substitui nem altera as licenças dos dados.

- **CNUC — Ministério do Meio Ambiente (MMA):** dados do Cadastro Nacional de Unidades de Conservação, com recorte utilizado pelo plugin. Atribuição: MMA/CNUC. O conjunto é disponibilizado sob **CC BY**; consulte os termos e a página da fonte: https://dados.mma.gov.br/pt_BR/dataset/unidadesdeconservacao.
- **Malha Municipal e limite do Paraná — IBGE:** arquivos da Malha Municipal 2024. Atribuição: Instituto Brasileiro de Geografia e Estatística (IBGE). Licença: **CC BY 4.0**. Fonte: https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/malhas_municipais/15774-malhas.html.
- **Unidades de conservação estaduais — IAT:** dados fornecidos pelo Instituto Água e Terra do Paraná (IAT). Atribuição: IAT. Fonte institucional: https://www.iat.pr.gov.br/Pagina/Mapas-e-Dados-Espaciais.
- **Unidade de conservação municipal de Guarapuava:** camada fornecida pelo IAT. Créditos: Instituto Água e Terra do Paraná (IAT) e Prefeitura Municipal de Guarapuava.
- **Unidades de conservação federais e RPPNs — ICMBio:** dados geoespaciais atribuídos ao Instituto Chico Mendes de Conservação da Biodiversidade (ICMBio). Fonte: https://www.gov.br/icmbio/pt-br/dados-icmbio/dados_geoespaciais/mapa-tematico-e-dados-geoestatisticos-das-unidades-de-conservacao-federais. Os termos específicos aplicáveis aos arquivos incluídos devem ser consultados na fonte do conjunto de dados.

Os dados podem ter sido recortados ou selecionados para o Paraná; consulte as fontes originais para os termos aplicáveis a cada conjunto.

## Licença

O código do plugin é distribuído sob a GNU General Public License versão 2 ou, a critério do usuário, qualquer versão posterior (GPL-2.0-or-later). Consulte o arquivo `LICENSE`.

As bases geográficas e demais materiais de terceiros incluídos neste pacote permanecem sujeitos aos termos de suas fontes originais; a licença do código do plugin não altera esses termos. Consulte as atribuições e fontes descritas acima e confirme as condições de redistribuição de cada conjunto de dados antes de publicar o repositório.
