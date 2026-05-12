# Radar Comercial 360º — Diagnóstico de Receita e Anomalias

Dashboard web simples em **Python + Streamlit** para análise comercial de uma base hipotética de água e esgoto.

O projeto foi criado para um processo seletivo da **SANOVA**, com foco em:

- recuperação de receita;
- identificação de possíveis fraudes, inconsistências e anomalias;
- detecção de padrões atípicos de consumo e faturamento;
- priorização de ações com maior retorno financeiro;
- estimativa de ganho potencial;
- cálculo de payback.

## Justificativa da ferramenta

Para esta aplicação prática, foi desenvolvida uma solução web interativa em **Python/Streamlit**, com foco em reprodutibilidade analítica, automação das regras de detecção de anomalias e facilidade de disponibilização via link.

Embora o Power BI seja uma ferramenta recomendada para visualização executiva, a abordagem adotada permite combinar tratamento de dados, modelagem analítica, priorização financeira e visualização interativa em uma única solução acessível pela web.

## Estrutura do projeto

```text
radar-comercial-360/
├── app.py
├── requirements.txt
├── README.md
└── data/
    └── Dados - Estudo Micromedição.xlsx
```

## Principais análises

O app apresenta:

- cabeçalho executivo;
- KPIs principais;
- faturamento mensal;
- volume mensal faturado;
- quantidade de anomalias por tipo;
- ranking das 10 maiores oportunidades de recuperação;
- tabela operacional de oportunidades;
- metodologia, premissas, limitações e próximos passos.

## Regras de anomalia implementadas

1. **Consumo zero recorrente**  
   Ligação ativa com consumo faturado igual a zero em 3 ou mais meses do histórico.

2. **Queda brusca de consumo**  
   Consumo recente inferior a 50% do histórico anterior.

3. **Ligação ativa sem faturamento**  
   Ligação ativa com volume consumido ou medido, mas valor total nulo ou muito baixo.

4. **Água consumida sem esgoto faturado**  
   Ligação com água e esgoto ativos, consumo/faturamento de água, mas sem cobrança relevante de esgoto.

5. **Faturamento incompatível com consumo**  
   Ligação com volume faturado, mas valor total muito abaixo da estimativa pela tarifa média.

6. **Consumo atípico alto**  
   Consumo médio acima do padrão da categoria.

7. **Consumo atípico baixo**  
   Consumo médio abaixo do padrão da categoria.

## Premissas financeiras

- Percentual de sucesso esperado: **70%**
- Custo de análise cadastral: **R$ 40**
- Custo de vistoria simples: **R$ 80**
- Custo de regularização comercial: **R$ 120**
- Custo de inspeção/troca de hidrômetro: **R$ 180**

## Fórmulas utilizadas

```text
tarifa média estimada = valor total faturado / volume total faturado
perda mensal estimada = diferença estimada de volume x tarifa média
ganho anual estimado = perda mensal estimada x 12 x percentual de sucesso
payback em meses = custo da ação / perda mensal estimada
```

## Como rodar localmente

### 1. Entrar na pasta do projeto

```bash
cd radar-comercial-360
```

### 2. Criar ambiente virtual

No Windows PowerShell:

```bash
python -m venv .venv
.venv\Scripts\activate
```

No Linux/Mac:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Instalar dependências

```bash
pip install -r requirements.txt
```

### 4. Rodar o app

```bash
streamlit run app.py
```

Depois disso, o navegador deve abrir automaticamente. Se não abrir, acesse o link local exibido no terminal, geralmente:

```text
http://localhost:8501
```

## Como publicar no Streamlit Cloud

1. Suba este projeto para um repositório no GitHub.
2. Acesse o Streamlit Community Cloud.
3. Clique em **New app**.
4. Selecione o repositório do projeto.
5. Em **Main file path**, informe:

```text
app.py
```

6. Clique em **Deploy**.

## Erros comuns

### Erro: arquivo Excel não encontrado

Confira se a planilha está exatamente neste caminho:

```text
data/Dados - Estudo Micromedição.xlsx
```

### Erro: módulo não encontrado

Rode novamente:

```bash
pip install -r requirements.txt
```

### Erro ao abrir no Streamlit Cloud

Verifique se os arquivos `app.py`, `requirements.txt` e a pasta `data/` foram enviados para o GitHub.

## Observação importante

As anomalias apontadas são **indícios analíticos**, não comprovação de fraude. A recomendação é validar as oportunidades de alta prioridade com equipes comerciais, cadastrais e/ou de campo.
