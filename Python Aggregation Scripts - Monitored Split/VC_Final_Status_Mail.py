import pandas as pd
from datetime import datetime as dt
import os
import requests
import getpass
from sqlalchemy import create_engine
import pyodbc
import sqlalchemy
from six.moves import urllib
import sys

# endpoint="DEV"
# Monitored_Accounts = False
# rerun_bool= False
endpoint = sys.argv[1]
Monitored_Accounts = sys.argv[2] == "True"
# rerun_bool = sys.argv[3]
print("Endpoint in Mail:",endpoint)
print("Monitored Accounts:",Monitored_Accounts)

monitored_label = '_MonAcc' if Monitored_Accounts else '_NonMonAcc'

server = os.getenv('SQL Server')
database = os.getenv('Database')

engine = sqlalchemy.create_engine(
                   "mssql+pyodbc:///?odbc_connect={}".format(urllib.parse.quote_plus(f"DRIVER=ODBC Driver 18 for SQL Server;SERVER={server};DATABASE={database};Authentication=ActiveDirectoryMsi;")),
                   echo=False)

env_user_name = getpass.getuser()
env_user_name = 'C:/Users/' + env_user_name

try:
    # config_query = "SELECT * FROM [Monitoring].[VC_Python_Config_Test]" #Test Configs
    
    config_query = "SELECT * FROM [Monitoring].[VC_Python_Config]" #PROD Configs
    master = pd.read_sql(config_query, con=engine)
except:
    # config = os.getenv('VC_Python_Config_Test') #Test Configs
    
    config = os.getenv('VC_Python_Config') #PROD Configs
    master=pd.read_csv(config)
master['Path'] = master['Path'].apply(lambda x: env_user_name+x)
master=master.set_index('File_Name').T.to_dict()

brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}.csv'
# if rerun_bool == False:
#     brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}.csv'
# if rerun_bool == True:
#     brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}_rerun.csv'
# if rerun_bool == False:
try:
    input_file_query = "SELECT * FROM [Monitoring].[VC_Input_File]"
    brand_input_date_file = pd.read_sql(input_file_query, con=engine)
except:
    pass
# if rerun_bool == True:
#     brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}_rerun.csv'
#     brand_input_date_file = pd.read_csv(brand_input_date_file_location)
rpa_process_date=brand_input_date_file['RPA_Process_Date'].iloc[0]

try:
    filter_accounts_query = "SELECT * FROM [Monitoring].[Filter_Accounts]"
    df_filter_accounts = pd.read_sql(filter_accounts_query,con=engine)
    df_filter_accounts = df_filter_accounts[df_filter_accounts['Portal'] == 'Vendor Central']
except:
    filter_accounts_list_location = master['ASIN Filtering Account List']['Path']
    df_filter_accounts = pd.read_csv(filter_accounts_list_location)
filter_accounts_list = list(df_filter_accounts.AccountName)

aggregation_consolidated_log_path = os.path.join(master['Detail Log File']['Path'], rpa_process_date.replace("-","") + f'_VC_Consolidated_log_file{monitored_label}.csv')
try:
    detail_log_query = "SELECT * FROM [Monitoring].[VC_Detail_Log]"
    aggregation_consolidated_log_file = pd.read_sql(detail_log_query,con=engine)
    
    aggregation_consolidated_log_file = aggregation_consolidated_log_file[aggregation_consolidated_log_file['RPA_Process_Date'].astype(str) == rpa_process_date ]
    aggregation_consolidated_log_file = aggregation_consolidated_log_file.sort_values(by = 'InsertedDateTime', ascending = True)
    aggregation_consolidated_log_file = aggregation_consolidated_log_file[aggregation_consolidated_log_file['InsertedDateTime'] == aggregation_consolidated_log_file['InsertedDateTime'].max()]
    aggregation_consolidated_log_file = aggregation_consolidated_log_file.drop_duplicates(subset = ['Brand_Name', 'Selected_Data_Date', 'RPA_Process_Date', 'Source'], keep = 'last')
except:
    pass
aggregation_consolidated_log_file.rename(columns = {'Column1':'Brand Name','Column2':'Status'},inplace=True)

download_log_file_path = os.path.join(master['Download Log File']['Path'], rpa_process_date.replace("-","") + f'_VC_Data_log{monitored_label}.csv')
try:
    download_log_query = "SELECT * FROM [Monitoring].[VC_Download_Log]"
    download_log_file = pd.read_sql(download_log_query,con=engine)
    download_log_file = download_log_file[download_log_file['RPA_Process_Date'].astype(str) == rpa_process_date ]
    download_log_file = download_log_file.sort_values(by = 'InsertedDateTime', ascending = True)
    download_log_file = download_log_file[download_log_file['InsertedDateTime'] == download_log_file['InsertedDateTime'].max()]
    download_log_file = download_log_file.drop_duplicates(subset = ['Brand_Name', 'Selected_Data_Date', 'RPA_Process_Date', 'Source'], keep = "last")
except:
    pass


download_log_file.rename(columns = {'Column1':'Brand Name','Column2':'Status'},inplace=True)

download_log_file_copy = download_log_file.copy()
aggregation_consolidated_log_file_copy = aggregation_consolidated_log_file.copy()

duplicacy_accounts_save_directory = master['ASIN Duplicacy Directory']['Path']
try:
    duplicacy_sets = pd.read_json(duplicacy_accounts_save_directory+rpa_process_date.replace("-","")+'_Duplicacy_accounts.json')
except:
    duplicacy_sets = pd.DataFrame()

exp_list = download_log_file[download_log_file['Status'] == 'Manufacturing Distributor view Unavailable']
exception_list = exp_list['Brand_Name'].tolist()


for exe in  exception_list:
    if 'Success' not in download_log_file_copy[download_log_file_copy['Brand_Name'] == exe]['Status'].tolist():
        download_log_file_copy = download_log_file_copy[download_log_file_copy['Brand_Name'] != exe]
        aggregation_consolidated_log_file_copy = aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Brand_Name'] != exe]

df_merged =aggregation_consolidated_log_file_copy.merge(download_log_file_copy, on=['Brand_Name', 
                                                               'Selected_Data_Date', 'RPA_Process_Date'], how='left', 
                                  suffixes=['_consolidated_log', '_download_log'])

df_merged = df_merged[df_merged.Status_consolidated_log == 'report download failed']

df_merged['RPA_Process_Date'] = df_merged['RPA_Process_Date'].astype(str) 
df_merged['Selected_Data_Date'] = df_merged['Selected_Data_Date'].astype(str)
 
def status(df):
    df_output = df[['Brand_Name', 'Selected_Data_Date', 'RPA_Process_Date', 'Status_download_log']]
    status_list = []
    for i in range(df.shape[0]):
        df_status = df.iloc[i,:]=='Failed'
        status_list.append(df_status[df_status].index[0]) #taking the columns name where failed is written
    df_output['Issue'] = status_list
    df_output['Issue'] = df_output[['Status_download_log', 'Issue']].apply(lambda x : x['Status_download_log'] if x['Issue'] == 'Data_Downloaded' else x['Issue'], axis=1)
    df_output['Issue'] = df_output['Issue'].apply(lambda x : 'Data_Downloaded' if x == 'Success' else x)
    df_output.drop(['Status_download_log'], axis=1, inplace=True)
    return df_output

replace_dict = {
    'report not found':'Reports Not available',
    'Fetched URL is empty':'Reports Not available',
    'Account Login Issue':'Login Issue',
    'Account validation failed':'Selected Account Validation',
    'Account not found':'Login Issue',
    'Date Validation':'Date Validation',
    'Data_Downloaded':'Report Download Failed',
    'report download failed':'Report Download Failure',
    'Columns_Validation':'Data Columns Validation',
    'Missing_ASIN':'Missing ASINs case',
    'Partial_Data':'Partial Data case',
    'ASIN_Duplication':'ASIN Duplication case',
    'Filtered_ASIN':'ASIN Filtering Failure',
}

df_report_level_issues = status(df_merged)
df_report_level_issues.columns = ['Brand_Name', 'Report Date', "RPA_Process_Date", 'Issue']
if df_report_level_issues.shape[0] != 0:
    df_report_level_issues.replace(replace_dict, inplace=True)
    report_level_issues = df_report_level_issues.to_dict(orient='records')
else:
    report_level_issues = [{'Status':'Successful run'}]

status = [
    {'Metric':'Total Accounts Found', 'Value':str(aggregation_consolidated_log_file.shape[0])},
    {'Metric':'Total Reports Available', 'Value':str(aggregation_consolidated_log_file_copy.shape[0])},
    {'Metric':'Total Reports Downloaded', 'Value':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Status']=='Success'].shape[0])},
    {'Metric':'Total Reports Failed', 'Value':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Status']=='report download failed'].shape[0])},
    {'Metric':'Success Rate', 'Value':str(int((aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Status']=='Success'].shape[0]/aggregation_consolidated_log_file_copy.shape[0])*100))+'%'}
]

login_issue = download_log_file_copy[download_log_file_copy['Status'].isin(['Account not found'])].shape[0]
account_validation_failure=download_log_file_copy[download_log_file_copy['Status'].isin(['Account validation failed'])].shape[0]
report_not_found = download_log_file_copy[download_log_file_copy['Status']=='report not found'].shape[0]
report_download_failed = aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Data_Downloaded']=='Failed'].shape[0] - login_issue - report_not_found - account_validation_failure


report_faliure_checkpoints = [
    {'Sr No.':1, 'Faliure Checkpoints':'Login Issue', '# Repots Failed':str(login_issue)},
    {'Sr No.':2, 'Faliure Checkpoints':'Account Validation', '# Repots Failed':str(account_validation_failure)},
    {'Sr No.':3, 'Faliure Checkpoints':'Report Not available', '# Repots Failed':str(report_not_found)},
    {'Sr No.':4, 'Faliure Checkpoints':'Report Download Failure', '# Repots Failed':str(report_download_failed)},
    {'Sr No.':5, 'Faliure Checkpoints':'Date Validation', '# Repots Failed':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Date_Validation']=='Failed'].shape[0])},
    {'Sr No.':6, 'Faliure Checkpoints':'Data Columns Validation', '# Repots Failed':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Columns_Validation']=='Failed'].shape[0])},
    {'Sr No.':7, 'Faliure Checkpoints':'Missing Asins case', '# Repots Failed':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Missing_ASIN']=='Failed'].shape[0])},
    {'Sr No.':8, 'Faliure Checkpoints':'Partial Data case', '# Repots Failed':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Partial_Data']=='Failed'].shape[0])},
    {'Sr No.':9, 'Faliure Checkpoints':'ASIN Duplication case', '# Repots Failed':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['ASIN_Duplication']=='Failed'].shape[0])},
    {'Sr No.':10, 'Faliure Checkpoints':'ASIN Filtering Failure', '# Repots Failed':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Filtered_ASIN']=='Failed'].shape[0])},
    {'Sr No.':'', 'Faliure Checkpoints':'Total Failed Reports', '# Repots Failed':str(aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Status']=='report download failed'].shape[0])}
]

agg_process_no = aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Aggregated_Data_Availability']=='Success'].shape[0]
data_cleaning_no = aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Data_Cleaning']=='Success'].shape[0]
agg_data_validation_no = aggregation_consolidated_log_file_copy[aggregation_consolidated_log_file_copy['Aggregated_Data_Validation']=='Success'].shape[0]
data_warehouse_no_filtered = aggregation_consolidated_log_file_copy[(aggregation_consolidated_log_file_copy['Brand_Name'].isin(filter_accounts_list))&(aggregation_consolidated_log_file_copy['Data_Warehouse_Load']=='Success')].shape[0]
data_warehouse_no_non_filtered = aggregation_consolidated_log_file_copy[(~aggregation_consolidated_log_file_copy['Brand_Name'].isin(filter_accounts_list))&(aggregation_consolidated_log_file_copy['Data_Warehouse_Load']=='Success')].shape[0]

if agg_process_no!=0 and data_cleaning_no!=0 and agg_data_validation_no!=0 and data_warehouse_no_filtered!=0 and data_warehouse_no_non_filtered!=0:
    agg_process = 'Yes'
    data_cleaning = 'Yes'
    agg_data_validation = 'Yes'
    data_warehouse_filtered = 'Yes'
    data_warehouse_non_filtered = 'Yes'
elif agg_process_no==0:
    agg_process = 'No'
    data_cleaning = '-'
    agg_data_validation = '-'
    data_warehouse_filtered = '-'
    data_warehouse_non_filtered = '-'
elif data_cleaning_no==0:
    agg_process = 'Yes'
    data_cleaning = 'No'
    agg_data_validation = '-'
    data_warehouse_filtered = '-'
    data_warehouse_non_filtered = '-'
elif agg_data_validation_no==0:
    agg_process = 'Yes'
    data_cleaning = 'Yes'
    agg_data_validation = 'No'
    data_warehouse_filtered = '-'
    data_warehouse_non_filtered = '-'
elif data_warehouse_no_filtered==0 and data_warehouse_no_non_filtered==0:
    agg_process = 'Yes'
    data_cleaning = 'Yes'
    agg_data_validation = 'Yes'
    data_warehouse_filtered = 'No'
    data_warehouse_non_filtered = 'No'
elif data_warehouse_no_filtered!=0 and data_warehouse_no_non_filtered==0:
    agg_process = 'Yes'
    data_cleaning = 'Yes'
    agg_data_validation = 'Yes'
    data_warehouse_filtered = 'Yes'
    data_warehouse_non_filtered = 'No'
elif data_warehouse_no_filtered==0 and data_warehouse_no_non_filtered!=0:
    agg_process = 'Yes'
    data_cleaning = 'Yes'
    agg_data_validation = 'Yes'
    data_warehouse_filtered = 'No'
    data_warehouse_non_filtered = 'Yes'
    
data_aggregation_checkpoints = [
    {'Sr No.':1, 'Process':'Aggregation Process', 'Successful?':agg_process},
    {'Sr No.':2, 'Process':'Data Cleaning', 'Successful?':data_cleaning},
    {'Sr No.':3, 'Process':'Aggregated Data Validation', 'Successful?':agg_data_validation},
    {'Sr No.':4, 'Process':'Uploaded to Blob Storage: Filter Accounts', 'Successful?':data_warehouse_filtered},
    {'Sr No.':5, 'Process':'Uploaded to Blob Storage: Non - Filter Accounts', 'Successful?':data_warehouse_non_filtered}
]

process_completion_query = "SELECT * FROM [Monitoring].[Process_Completion]"
process_completion_table = pd.read_sql(process_completion_query, con=engine)

vm_names = list(set (brand_input_date_file['VM_Name']))

# process_completion_table = process_completion_table[process_completion_table['RPA_Process_Date'].astype(str) == rpa_process_date]
# process_completion_table = process_completion_table[process_completion_table['Portal'] == 'Vendor Central']
# process_completion_table = process_completion_table.drop_duplicates(subset = ['VM_Name'], keep = 'last')

# vm_level_status = []

process_completion_table = process_completion_table[process_completion_table['Portal'] == 'Vendor Central']
process_completion_table = process_completion_table.sort_values(by='RPA_Process_Date', ascending=False)
# Keep the latest row per VM_Name
process_completion_table = process_completion_table.groupby('VM_Name', as_index=False).first()
# Now filter only today's runs
process_completion_table = process_completion_table[process_completion_table['RPA_Process_Date'].dt.date == dt.today().date()]

vm_level_status = []
row = process_completion_table.iloc[0] 
vm_level_status.append({'Sr No.':1, 'VM Name':row['VM_Name'], 'Status':row['Status']})

monitored_accounts_status = [
    {
        'Sr No.': 1,
        'Region': 'Monitored_Accounts',
        'Boolean': Monitored_Accounts
    }
]

input_json = {
    'data source':'VC',
    'status':status,
    'report_faliure_checkpoints':report_faliure_checkpoints,
    'data_aggregation_checkpoints':data_aggregation_checkpoints,
    'vm_level_status':vm_level_status,
    'report_level_issues':report_level_issues,
    'Monitored_Accounts':Monitored_Accounts,
    'Monitored_Accounts_Status':monitored_accounts_status
}
  
if endpoint != "PROD":  
    # DEV URL
    url = 'https://vorys-diversiondiagnostics-lapp-dev.azurewebsites.net:443/api/AVC-Monitored_Split/triggers/manual/invoke?api-version=2022-05-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=ahkS8dLovNVZSg5v3PRORzPitGZ68ddBs8IpoW8fQf4'
    # url = 'https://vorys-diversiondiagnostics-lapp-dev.azurewebsites.net:443/api/AVC_Decoupling/triggers/manual/invoke?api-version=2022-05-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=RN2_Yums_cisslN96ilApoR6xTF5KJAkcQv4niRAgsY'
else:
    # PROD URL
    url = 'https://pec-rpa-logic-prod.azurewebsites.net:443/api/AVC_Monitored_Split/triggers/manual/invoke?api-version=2022-05-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=mZKKrPeL-U4i3CADYjzyFescA7vuDuTeuhKHMxbYSHU'
    # url = 'https://vorys-diversiondiagnostics-lapp-dev.azurewebsites.net:443/api/AVC_Decoupling/triggers/manual/invoke?api-version=2022-05-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=RN2_Yums_cisslN96ilApoR6xTF5KJAkcQv4niRAgsY'

r = requests.post(url,json=input_json)
print(r.text)

# Triggers separate email when new ASIN Duplicate set is identified
if len(duplicacy_sets)!=0:
    # duplicacy_sets['Region - Account'][1]
    rows=[]
    for i, row in duplicacy_sets.iterrows():
        dict_row = {'Sr No. ': i+1, 'RPA Process Date': row['Data Start Date'], 'Duplicacy Accounts': row['Account Pairs']}
        rows.append(dict_row)
    # print(rows)
    asin_duplicacy_json={
        'data source':'VC',
        'asin_duplicacy_sets':rows
    }
    if endpoint != "PROD":
        # DEV URL
        dup_url = "https://vorys-diversiondiagnostics-lapp-dev.azurewebsites.net:443/api/VC-ASINDuplication_Email/triggers/manual/invoke?api-version=2022-05-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=gLKGCHBy7foV7A7UqgRJDW6RRtTR0gB3LBVSW4pzzUs"
    else:    
        # PROD URL
        dup_url = "https://pec-rpa-logic-prod.azurewebsites.net:443/api/VC-ASINDuplicationEmail/triggers/manual/invoke?api-version=2022-05-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=NltYRWHn1deTt6PUZCmCW0p0Y47qBCG7WbkHu9ZtsJg"
    dup_r = requests.post(dup_url,json=asin_duplicacy_json)

