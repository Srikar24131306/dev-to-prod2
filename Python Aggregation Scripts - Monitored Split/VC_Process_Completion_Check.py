import pandas as pd
from datetime import datetime as dt
import os
import requests
import getpass
from sqlalchemy import create_engine
import pyodbc
import sqlalchemy
from six.moves import urllib
import warnings    
import time
import sys
warnings.filterwarnings("ignore")

server = os.getenv('SQL Server')
database = os.getenv('Database')

engine = sqlalchemy.create_engine(
                   "mssql+pyodbc:///?odbc_connect={}".format(urllib.parse.quote_plus(f"DRIVER=ODBC Driver 18 for SQL Server;SERVER={server};DATABASE={database};Authentication=ActiveDirectoryMsi;")),
                   echo=False)
env_user_name = getpass.getuser()
env_user_name = 'C:/Users/' + env_user_name
# endpoint='DEV'
# Monitored_Accounts = True
# rerun_bool = False
endpoint = sys.argv[1]
Monitored_Accounts = sys.argv[2] == "True"
# rerun_bool = sys.argv[3] 
print("Endpoint Process Completion:",endpoint)
print("Monitored Accounts:",Monitored_Accounts)

monitored_label = '_MonAcc' if Monitored_Accounts else '_NonMonAcc'

try:
    # config_query = "SELECT * FROM [Monitoring].[VC_Python_Config_Test]" #Test Configs
    
    config_query = "SELECT * FROM [Monitoring].[VC_Python_Config]" #PROD Configs
    master = pd.read_sql(config_query, con=engine)
except:
    # config = os.getenv('VC_Python_Config_Test') #Test Configs
    
    config = os.getenv('VC_Python_Config') #PROD Configs
    master=pd.read_csv(config)
master['Path'] = master['Path'].apply(lambda x: env_user_name + x)
master=master.set_index('File_Name').T.to_dict()

try:
    input_file_query = "SELECT * FROM [Monitoring].[VC_Input_File]"
    brand_input_date_file = pd.read_sql(input_file_query, con=engine)
except:
    brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}.csv'
    brand_input_date_file = pd.read_csv(brand_input_date_file_location)
rpa_process_date=brand_input_date_file['RPA_Process_Date'].iloc[0]

prod_vm_query = "SELECT * FROM [Monitoring].[PROD_VMs]"
prod_vm = pd.read_sql(prod_vm_query, con = engine)
vm_names = set (prod_vm['VM_Name'])
# vm_names.add("VC Test decoupling")
checks = 0
while checks < 13:    
    checks = checks + 1
    process_completion_query = "SELECT * FROM [Monitoring].[Process_Completion]"
    process_completion = pd.read_sql(process_completion_query, con = engine)
 
# Test Logic:     
    process_completion = process_completion[process_completion['Portal'] == 'Vendor Central']
    # Sorting the process_completion df by time (latest to oldest)
    process_completion = process_completion.sort_values(by='RPA_Process_Date', ascending=False)
    # Keep the latest row per VM_Name
    process_completion = process_completion.groupby('VM_Name', as_index=False).first()
    # Now filter only today's runs
    process_completion = process_completion[process_completion['RPA_Process_Date'].dt.date == dt.today().date()]
    vm_process_completion = set (process_completion['VM_Name'])
    
    if  vm_names != vm_process_completion:
        time.sleep(0)
    else:
        break
#Invoking Email Batch File
from subprocess import call
call([master['Final Mail Bat file']['Path'],env_user_name,endpoint,str(Monitored_Accounts)])