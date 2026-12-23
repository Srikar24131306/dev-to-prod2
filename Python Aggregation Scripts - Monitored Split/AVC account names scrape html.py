#!/usr/bin/env python
# coding: utf-8

import pandas as pd
from bs4 import BeautifulSoup as bs
import requests
import re
import os
from datetime import date as dt
from datetime import timedelta
import getpass
from sqlalchemy import create_engine
import pyodbc
import sqlalchemy
from six.moves import urllib

server = os.getenv('SQL Server')
database = os.getenv('Database')

engine = sqlalchemy.create_engine(
                   "mssql+pyodbc:///?odbc_connect={}".format(urllib.parse.quote_plus(f"DRIVER=ODBC Driver 18 for SQL Server;SERVER={server};DATABASE={database};Authentication=ActiveDirectoryMsi;")),
                   echo=False)
try:
    # config_query = "SELECT * FROM [Monitoring].[VC_Python_Config_Test]" #Test Configs
    
    config_query = "SELECT * FROM [Monitoring].[VC_Python_Config]" #PROD Configs
    master = pd.read_sql(config_query, con=engine)
except:
    # config = os.getenv('VC_Python_Config_Test') #Test Configs
    
    config = os.getenv('VC_Python_Config') #PROD Configs
    master=pd.read_csv(config)

env_user_name = getpass.getuser()
env_user_name = 'C:/Users/' + env_user_name

master['Path'] = master['Path'].apply(lambda x: env_user_name+x)
master=master.set_index('File_Name').T.to_dict()

if getpass.getuser() == "ia_e360-rpa-prod":
    query = "SELECT * FROM [Monitoring].[VC_Portal_User_Account]"
    #connect SQL and read sources file
    sources_df = pd.read_sql(query,con=engine)
    sources = list(sources_df['Source'])
    
    accounts = []
    sources_list = []

    for source in sources:
        html_file_location = master['Brand Names Download Directory']['Path'] + "{}AmazonVC_{}.htm".format(dt.today().strftime("%Y%m%d"),source.split("@")[0])
        brand_names_location = master['Account Names']['Path']
        
        
        html = open(os.path.join(html_file_location), encoding="utf8")
        soup = bs(html, 'html.parser')
        regex = re.compile('.*full-page-account-switcher-.*')
        results = soup.find_all('button',{'class':regex})
      
        accounts_current = [result.get_text(strip=True).replace("(current)", "").strip() for result in results if re.match(r"^(US|CA|DE|FR|GB|IT|ES|NL|SE|JP|PL|AU)\s*-", result.get_text(strip=True))
             and result.text.strip().lower() != "select account"]
        # regex = re.compile('.*full-page-account-switcher-.*')
        # results = soup.find_all('button',{'class':regex})
        # accounts_current = [result.text.replace("(current)","").strip() for result in results if result.text.strip().lower() != "select account"]
        source_list = [source for _ in range(len(accounts_current))]
        accounts += accounts_current
        sources_list += source_list
    
    len(accounts)
     
    vc_brand_names = pd.DataFrame(columns=['Brand_Name','Status'])
    vc_brand_names['Brand_Name'] = accounts
    if vc_brand_names.shape[0]>1:
        n = 1
    
        rows_per_vm = len(vc_brand_names) // n
        remainder = len(vc_brand_names) % n
        
        vms = ['ia_e360-rpa-prod'] * (rows_per_vm + (1 if remainder > 0 else 0)) + \
              ['VM2'] * (rows_per_vm + (1 if remainder > 1 else 0)) + \
              ['VM3'] * (rows_per_vm)
        
        vc_brand_names['Source'] = sources_list
        vc_brand_names = vc_brand_names.drop_duplicates(subset = 'Brand_Name', keep = 'last')
        vc_brand_names['VM_Name'] = vms[:len(vc_brand_names)]
        vc_brand_names['Updated_Date'] = dt.today().strftime("%Y-%m-%d")
        
        # vc_brand_names = pd.read_csv("Desktop/Amazon SC VC Business Reports/Vendor Central RPA/Data/Outputs/VC Brand Names/Brand Names.csv")
        vc_brand_names.to_sql('VC_Brand_Names', con=engine, if_exists='append',index=False,schema='Monitoring')
    
        connection = engine.connect()
    
        # # Execute the SQL query to delete all rows
        # connection.execute("DELETE FROM Monitoring.VC_Brand_Names WHERE CAST(Updated_Date AS DATE) != '2026-08-12');")
 # connection.execute("DELETE FROM Monitoring.VC_Brand_Names")
        connection.execute("DELETE FROM Monitoring.VC_Brand_Names WHERE CAST(Updated_Date AS DATE) != CAST(GETDATE() AS DATE);")
    
        # # Close the connection
        connection.close()
        # connection.execute("DELETE FROM Monitoring.VC_Brand_Names WHERE CAST(Updated_Date AS DATE) != '2025-07-15';")
        
        # vc_brand_names = vc_brand_names[vc_brand_names['VM_Name'] == getpass.getuser()]
        # vc_brand_names = vc_brand_names[vc_brand_names['Brand_Name'] !='Select account']
        vc_brand_names.to_csv(brand_names_location+'Brand Names.csv',index=False)
        # vc_brand_names.to_csv(brand_names_location+'{}_Brand Names.csv'.format(dt.today().strftime("%Y%m%d")),index=False)
else:
    brand_names_query = "SELECT * FROM [Monitoring].[VC_Brand_Names]"
    vc_brand_names = pd.read_sql(brand_names_query, con=engine)
    vc_brand_names = vc_brand_names[vc_brand_names['VM_Name'] == getpass.getuser()]
    vc_brand_names.to_csv(brand_names_location+'Brand Names.csv',index=False)