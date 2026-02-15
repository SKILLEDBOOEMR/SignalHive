import psycopg2

db = psycopg2.connect(
    host = 'localhost',
    database = 'stock_data',
    user='postgres',
    password = '1234'
)

cursor = db.cursor()

def see_data_status():

    query = """
    SELECT 
        COUNT(stock_ticker) AS stck_cnt,
        COUNT(CASE WHEN gross_margin <> 0 THEN 1 END) AS gm,
        COUNT(CASE WHEN roic <> 0 THEN 1 END) AS roc,
        COUNT(CASE WHEN current_ratio <> 0 THEN 1 END) AS cur_rat,
        COUNT(CASE WHEN interest_coverage_ratio <> 0 THEN 1 END) AS icr,
        COUNT(CASE WHEN debt_to_ebitda <> 0 THEN 1 END) AS dte,
        COUNT(CASE WHEN pe <> 0 THEN 1 END) AS p,
        COUNT(CASE WHEN peg <> 0 THEN 1 END) AS pg,
        COUNT(CASE WHEN fcf_yield <> 0 THEN 1 END) AS fcfy,
        COUNT(CASE WHEN beta <> 0 THEN 1 END) AS bta 
    FROM main_table
    """


    cursor.execute(query)
    data = list(cursor.fetchall()[0])
    original_size = data[0]
    data.pop(0)
    header = ["Gross Margin", "ROIC","Current Ratio","Interest Coverage Ratio", "Debt to Ebitda", "PE ratio", "PEG ratio", "fcf yield ratio","beta"]

    for i in range(len(header)):
        print(f'{header[i]} compared to ticker avaialable: {(data[i]/original_size) * 100} %')

def exec_query(query):
    cursor.execute(query)
    data = cursor.fetchall()
    print(data)

def view_edgar_cik_table():
    cursor.execute("SELECT * FROM ticker_to_cik")
    data = cursor.fetchall()
    print(data)

if __name__ == "__main__":
    #exec_query("SELECT * FROM main_table WHERE stock_ticker = 'AAPL' ;") #Overall data quality check
    #cursor.execute("DROP TABLE main_table") #Incase i need to reset
    #db.commit()
    #see_data_status() #See how complete the data is
    view_edgar_cik_table()
    pass