import pandas as pd
import numpy as np
import glob
from datetime import datetime as dt
from datetime import timedelta
import os
import shutil
import getpass
from sqlalchemy import create_engine
import pyodbc
import sqlalchemy
from six.moves import urllib
import sys
import warnings

warnings.filterwarnings("ignore")

server = os.getenv('SQL Server')
database = os.getenv('Database')

engine = sqlalchemy.create_engine(
                   "mssql+pyodbc:///?odbc_connect={}".format(urllib.parse.quote_plus(f"DRIVER=ODBC Driver 18 for SQL Server;SERVER={server};DATABASE={database};Authentication=ActiveDirectoryMsi;")),
                   echo=False)


env_user_name = getpass.getuser()
env_user_name = 'C:/Users/' + env_user_name

sys.path.append(r''+env_user_name+'\Desktop\Amazon SC VC Business Reports\Vendor Central RPA\Python Aggregation Scripts')
from VendorCentral_AggregatedCode_UtlityFunctions import *

# rerun_bool = False
# data_upload = True
# endpoint  ="PROD"
# Monitored_Accounts = True


rerun_bool = False
arg = sys.argv[1]
print("Arg: ",arg)
rerun_bool = arg == "True"
print("Rerun Bool: ",rerun_bool)
data_upload = sys.argv[2] == "True"
endpoint = sys.argv[3]
Monitored_Accounts = sys.argv[4] == "True"
print("Data Upload Refactored:",data_upload)
print("Endpoint Refactored:",endpoint)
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
master['Path'] = master['Path'].apply(lambda x: env_user_name+x)
master=master.set_index('File_Name').T.to_dict()
region_dictionary_location=master['Region Dictionary']['Path']

business_reports_download_folder_location = master['File List']['Path']
currency_map_file_location = master['Currency Mapping File']['Path']
beta_column_manipulation_file_location=master["Beta Column Manipulation File"]['Path']
filter_accounts_list_location = master['ASIN Filtering Account List']['Path']
monitored_asins_directory=master['Monitored ASINs']['Path']
# brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}.csv'
if rerun_bool == False:
    brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}.csv'
if rerun_bool == True:
    brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}_rerun.csv'

consolidated_status_log_file_location  = master['RPA Process Logs']['Path'] + 'VC Brands Consolidated Status Log.csv'

# reading exclude ASINs and exclude ASINs account list
df_exclude_asins_location = filter_accounts_list_location.replace("VC_monitored_ASIN_filtering_account_list.csv", "Exclude_ASINs_list.csv")
df_exclude_asins = pd.read_csv(df_exclude_asins_location)
exclude_asin_account_list_location = filter_accounts_list_location.replace("VC_monitored_ASIN_filtering_account_list.csv", "Exclude_ASINs_account_list.csv")
exclude_asin_account_list = pd.read_csv(exclude_asin_account_list_location)
exclude_asin_account_list = list(exclude_asin_account_list['Account_name'])
if rerun_bool == False:
    try:
        input_file_query = "SELECT * FROM [Monitoring].[VC_Input_File]"
        brand_input_date_file = pd.read_sql(input_file_query, con=engine)
    except:
        brand_input_date_file = pd.read_csv(brand_input_date_file_location)
if rerun_bool == True:
    brand_input_date_file_location = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}_rerun.csv'
    brand_input_date_file = pd.read_csv(brand_input_date_file_location)
brand_input_date_file = brand_input_date_file[brand_input_date_file['VM_Name'] == getpass.getuser()]

try:
    col_match_query = "SELECT * FROM [Monitoring].[VC_Column_Mapping]"
    col_match = pd.read_sql(col_match_query, con=engine)
except:
    col_match=pd.read_excel(master['Mapping File']['Path'], sheet_name="Sheet2")

try:
    col_add_query = "SELECT * FROM [Monitoring].[VC_Beta_Sales]"
    col_add = pd.read_sql(col_add_query, con=engine)
except:
    col_add=pd.read_excel(master["Beta Column Manipulation File"]['Path'],sheet_name="Column Mapper")
    

try:
    consolidated_log_query = "SELECT * FROM [Monitoring].[VC_Consolidated_Log]"
    consolidated_status_log = pd.read_sql(consolidated_log_query, con=engine)
except:
    consolidated_status_log = pd.read_csv(consolidated_status_log_file_location)

try:
    currency_query = "SELECT * FROM [Monitoring].[VC_Currency_Mapping]"
    currency_map = pd.read_sql(currency_query,con=engine)
except:
    currency_map = pd.read_csv(currency_map_file_location)
    
currency_map = currency_map.set_index('Region').T.to_dict()

rpa_process_date=brand_input_date_file['RPA_Process_Date'].iloc[0]
rpa_process_date_time = dt.now()
detail_log_file_location = master['Detail Log File']['Path'] + rpa_process_date.replace("-","") + f'_VC_Consolidated_log_file{monitored_label}.csv'
detail_log_run1_file_location = master['Detail Log File']['Path'] + rpa_process_date.replace("-","") + f'_VC_Consolidated_log_file{monitored_label}_run1.csv'


if rerun_bool == True:
    # Combining download logs
    download_log_file_location = master['Download Log File']['Path'] + rpa_process_date.replace("-","") + f'_VC_Data_log{monitored_label}.csv'
    # download_log_run1_file_location = master['Download Log File']['Path'] + rpa_process_date.replace("-","") + f'_VC_Data_log{monitored_label}_run1.csv'
    download_log_rerun_file_location = master['Download Log File']['Path'] + rpa_process_date.replace("-","") + f'_VC_Data_log{monitored_label}_run2.csv'
    
    download_log = pd.read_csv(download_log_rerun_file_location)
    # download_log["Status"] = "Success"
    download_log_rerun = pd.read_csv(download_log_rerun_file_location)
    final_download_log = download_log.copy()

    final_download_log.set_index(['Brand_Name', 'Selected_Data_Date','Source'], inplace=True)
    download_log_rerun.set_index(['Brand_Name', 'Selected_Data_Date','Source'], inplace=True)

    final_download_log.update(download_log_rerun)
    final_download_log.reset_index(inplace = True)
    # final_download_log = final_download_log.merge(brand_input_date_file[['Brand_Name','Source','VM_Name']],on='Brand_Name',how='left')
    final_download_log = final_download_log[['Brand_Name', 'Status', 'Selected_Data_Date', 'RPA_Process_Date','Source','Report_Download_start_time','Report_Download_end_time','VM_Name']]
    
    final_download_log.to_csv(download_log_file_location, index = False)
if rerun_bool == False:    
    download_log_file_location = master['Download Log File']['Path'] + rpa_process_date.replace("-","") + f'_VC_Data_log{monitored_label}.csv'
    download_log_run1_file_location = master['Download Log File']['Path'] + rpa_process_date.replace("-","") + f'_VC_Data_log{monitored_label}_run1.csv'
    # download_log_rerun_file_location = master['Download Log File']['Path'] + rpa_process_date.replace("-","") + f'_VC_Data_log{monitored_label}_run2.csv'
    # download_log_rerun_file_location = download_log_run1_file_location
    download_log = pd.read_csv(download_log_run1_file_location)
    # download_log_rerun['RPA_Process_Date']='2026-10-01'
    # download_log["Status"] = "Success"
    # download_log_rerun = pd.read_csv(download_log_rerun_file_location)
    final_download_log = download_log.copy()

    final_download_log.set_index(['Brand_Name', 'Selected_Data_Date','Source'], inplace=True)
    # download_log_rerun.set_index(['Brand_Name', 'Selected_Data_Date','Source'], inplace=True)

    # final_download_log.update(download_log_rerun)
    final_download_log.reset_index(inplace = True)
    # final_download_log = final_download_log.merge(brand_input_date_file[['Brand_Name','Source','VM_Name']],on='Brand_Name',how='left')
    final_download_log = final_download_log[['Brand_Name', 'Status', 'Selected_Data_Date', 'RPA_Process_Date','Source','Report_Download_start_time','Report_Download_end_time','VM_Name']]
    
    final_download_log.to_csv(download_log_file_location, index = False)

detail_log_file = brand_input_date_file.copy()
detail_log_file['Selected_Data_Date'] = pd.to_datetime(detail_log_file['Selected_Data_Date'])
detail_log_file['RPA_Process_Date']=pd.to_datetime(detail_log_file['RPA_Process_Date'])
detail_log_file['Selected_Data_Date'] = detail_log_file["Selected_Data_Date"].dt.strftime('%Y-%m-%d')
detail_log_file['RPA_Process_Date'] = detail_log_file["RPA_Process_Date"].dt.strftime('%Y-%m-%d')

# Importing list of account name to be filtered for Monitored ASINs from Config
try:
    filter_accounts_query = "SELECT * FROM [Monitoring].[Filter_Accounts]"
    df_filter_accounts = pd.read_sql(filter_accounts_query,con=engine)
    df_filter_accounts = df_filter_accounts[df_filter_accounts['Portal'] == 'Vendor Central']
except:
    filter_accounts_list_location = master['ASIN Filtering Account List']['Path']
    df_filter_accounts = pd.read_csv(filter_accounts_list_location)
filter_accounts_list = list(df_filter_accounts.AccountName)
# filter_accounts_list = list(df_filter_accounts.Account_name)

df_monitored_asins=import_monitored_asins(rpa_process_date,monitored_asins_directory)

detail_log_file[['Data_Downloaded','Filtered_ASIN','Date_Validation' ,'Columns_Validation', 'Missing_ASIN' ,'Partial_Data', 'Aggregated_Data_Availability','Data_Cleaning','ASIN_Duplication','Aggregated_Data_Validation','Data_Warehouse_Load']] = np.NaN
aggregated_df = pd.DataFrame()

aggregated_df, detail_log_file = data_aggregation(brand_input_date_file,aggregated_df,business_reports_download_folder_location,detail_log_file,col_match,col_add,consolidated_status_log,rpa_process_date,df_monitored_asins,filter_accounts_list,df_exclude_asins,exclude_asin_account_list)

if len(aggregated_df)!=0:    
    detail_log_file.loc[detail_log_file[detail_log_file['Status'].isnull()].index,'Aggregated_Data_Availability'] = 'Success'
        
    aggregated_df, data_clean_flag = data_cleaning(aggregated_df,currency_map)
    if data_clean_flag == 'Success':
        detail_log_file.loc[detail_log_file[detail_log_file['Status'].isnull()].index,'Data_Cleaning'] = data_clean_flag
        
        duplicacy_accounts, aggregated_df, detail_log_file = asin_duplication(aggregated_df, detail_log_file)

        aggregated_data_validation_flag = sales_number_validation(aggregated_df,detail_log_file,business_reports_download_folder_location,col_match,df_monitored_asins,filter_accounts_list,df_exclude_asins,exclude_asin_account_list)
        if aggregated_data_validation_flag == 'Success':
            detail_log_file.loc[detail_log_file[detail_log_file['Status'].isnull()].index,'Aggregated_Data_Validation'] = aggregated_data_validation_flag
            
            data_load_flag = 'Success'
            data_load_flag_filter_accounts = 'Success'
            if rerun_bool == True:
                data_load_flag,data_load_flag_filter_accounts = data_load(aggregated_df, rpa_process_date,filter_accounts_list,data_upload)
            if rerun_bool == False:
                data_load_flag,data_load_flag_filter_accounts = data_load(aggregated_df, rpa_process_date,filter_accounts_list,data_upload)
            
            if data_load_flag == 'Success':
                detail_log_file.loc[detail_log_file.loc[(~detail_log_file['Brand_Name'].isin(filter_accounts_list))&(detail_log_file['Status'].isnull())].index,'Data_Warehouse_Load'] = data_load_flag
                detail_log_file.loc[detail_log_file.loc[(~detail_log_file['Brand_Name'].isin(filter_accounts_list))&(detail_log_file['Status'].isnull())].index,'Status'] = 'Success'
            else:
                
                detail_log_file.loc[detail_log_file.loc[(~detail_log_file['Brand_Name'].isin(filter_accounts_list))&(detail_log_file['Status'].isnull())].index,'Data_Warehouse_Load'] = data_load_flag
                detail_log_file.loc[detail_log_file.loc[(~detail_log_file['Brand_Name'].isin(filter_accounts_list))&(detail_log_file['Status'].isnull())].index,'Status'] = 'report download failed'
                
            if data_load_flag_filter_accounts == 'Success':
                detail_log_file.loc[detail_log_file.loc[(detail_log_file['Brand_Name'].isin(filter_accounts_list))&(detail_log_file['Status'].isnull())].index,'Data_Warehouse_Load'] = data_load_flag_filter_accounts
                detail_log_file.loc[detail_log_file.loc[(detail_log_file['Brand_Name'].isin(filter_accounts_list))&(detail_log_file['Status'].isnull())].index,'Status'] = 'Success'
            else:
                detail_log_file.loc[detail_log_file.loc[(detail_log_file['Brand_Name'].isin(filter_accounts_list))&(detail_log_file['Status'].isnull())].index,'Data_Warehouse_Load'] = data_load_flag_filter_accounts
                detail_log_file.loc[detail_log_file.loc[(detail_log_file['Brand_Name'].isin(filter_accounts_list))&(detail_log_file['Status'].isnull())].index,'Status'] = 'report download failed'            
                
        else:
            detail_log_file.loc[detail_log_file[detail_log_file['Status'].isnull()].index,'Aggregated_Data_Validation'] = aggregated_data_validation_flag
            detail_log_file['Status'] = 'report download failed'        
        
    else:
       detail_log_file.loc[detail_log_file[detail_log_file['Status'].isnull()].index,'Data_Cleaning'] = data_clean_flag
       detail_log_file['Status'] = 'report download failed'
            
else:    
    detail_log_file.loc[detail_log_file[detail_log_file['Status'].isnull()].index,'Aggregated_Data_Availability'] = 'Failed'
    detail_log_file['Status'] = 'report download failed'
    

    
if rerun_bool == True:
    # file_delete_directory=business_reports_download_folder_location = master['File List']['Path']
    # filelist = glob.glob(file_delete_directory)
    # for f in filelist:
    #     os.remove(f)
    
    file_save_directory = master['Archive directory']['Path'] + rpa_process_date.replace("-","")

    if not os.path.exists(file_save_directory):
        os.mkdir(file_save_directory)
        
    download_file_list = glob.glob(master['File List']['Path'])
    for file in download_file_list:
        shutil.move(file, file_save_directory + '\\' + file.split('\\')[-1])
     


    # file_delete_directory_json=business_reports_download_folder_location = master['AVC Aggregated Report']['Path']
    # filelist = glob.glob(file_delete_directory_json)
    # for f in filelist:
    #     os.remove(f)
   
    detail_log_file.to_csv(detail_log_file_location,index=False)
if rerun_bool == False:
    file_save_directory = master['Archive directory']['Path'] + rpa_process_date.replace("-","")

    if not os.path.exists(file_save_directory):
        os.mkdir(file_save_directory)
        
    download_file_list = glob.glob(master['File List']['Path'])
    for file in download_file_list:
        shutil.move(file, file_save_directory + '\\' + file.split('\\')[-1])
   
    detail_log_file.to_csv(detail_log_file_location,index=False)
    
if rerun_bool == False:
    detail_log_file.to_csv(detail_log_file_location,index=False)
    detail_log_file.to_csv(detail_log_run1_file_location,index=False)

if len(duplicacy_accounts)!=0:
    duplicacy_accounts_save_directory = master['ASIN Duplicacy Directory']['Path']
    duplicacy_accounts.to_json(duplicacy_accounts_save_directory+rpa_process_date.replace("-","")+'_Duplicacy_accounts.json')

# Final RPA Status log Creation and appending to SQL tables
if rerun_bool == True:
    final_status_log = final_download_log.copy()
    temp_log = detail_log_file[['Brand_Name', 'Selected_Data_Date','Status']]
    
    final_status_log.drop_duplicates(subset=['Brand_Name', 'Selected_Data_Date'],keep='last',inplace=True)
    temp_log.drop_duplicates(subset=['Brand_Name', 'Selected_Data_Date'],keep='last',inplace=True)

    final_status_log.set_index(['Brand_Name', 'Selected_Data_Date'], inplace=True)
    temp_log.set_index(['Brand_Name', 'Selected_Data_Date'], inplace=True)

    final_status_log.update(temp_log)
    final_status_log.reset_index(inplace = True)

    final_status_log['Portal'] = 'Vendor Central'
    final_status_log['Merchant ID'] = 'Amazon'
    final_status_log['Source'] = 'amazonvscentral@vorys.com'
    
    final_status_log[['Region', 'Account Name']] = final_status_log['Brand_Name'].str.split(' - ', 1, expand= True)
    try:
        region_query = "SELECT * FROM [Monitoring].[Region_Dictionary]" #PROD Configs
        region_df = pd.read_sql(region_query, con=engine)
    except:
        region_df=pd.read_csv(region_dictionary_location)
    region_dict = pd.Series(region_df.country_name.values, index=region_df.abbreviation).to_dict()
    # region_dict = {'US':'United States','GB':'Great Britain','CA':'Canada','DE':'Germany','FR':'France'}
    final_status_log['Region'] = final_status_log['Region'].map(region_dict)
    final_status_log.drop(columns = 'Brand_Name', inplace = True)
    # final_status_log = final_status_log[['Portal', 'Merchant ID', 'Region', 'Account Name', 'Status', 'Selected Data Date', 'RPA Process Date','Report Download start time','Report Download end time', 'Source']]
    final_status_log.rename(columns = {'Region':'Regions'},inplace=True)
    final_status_log = final_status_log[['Portal', 'Merchant ID', 'Regions', 'Account Name', 'Status', 'Selected_Data_Date', 'RPA_Process_Date', 'Report_Download_start_time','Report_Download_end_time','Source']]
    final_status_log = final_status_log.astype(str)
    
    final_status_log['Selected_Data_Date'] = pd.to_datetime(final_status_log['Selected_Data_Date']).dt.date
    final_status_log['RPA_Process_Date'] = pd.to_datetime(final_status_log['RPA_Process_Date']).dt.date
    final_status_log['Report_Download_start_time'] = pd.to_datetime(final_status_log['Report_Download_start_time'])
    final_status_log['Report_Download_end_time'] = pd.to_datetime(final_status_log['Report_Download_end_time'])
    final_status_log.columns = final_status_log.columns.str.replace(' ', '_')
    final_status_log.columns = [col.upper() for col in final_status_log.columns]
    final_status_log.to_sql('RPA_Report_Download_Logs', con=engine, if_exists='append',index=False,schema='Monitoring')
    
    # Download Log Upload
    final_download_log.rename(columns={'Report_Download_start_time':'Report_Download_Start_Time','Report_Download_end_time':'Report_Download_End_Time'},inplace=True)
    final_download_log['InsertedDateTime'] = dt.now()
    final_download_log.to_sql('VC_Download_Log', con=engine, if_exists='append',index=False,schema='Monitoring')
    
    # Detail Log Upload
    detail_log_file['InsertedDateTime'] =dt.now()
    detail_log_file.to_sql('VC_Detail_Log', con=engine, if_exists='append',index=False,schema='Monitoring')
    
    # Upload Process Completion to SQL
    data = {'VM_Name':[getpass.getuser()],'Portal':['Vendor Central'],'RPA_Process_Date':[rpa_process_date_time],'Status':['Success']}
    process_completion_df = pd.DataFrame(data)
    process_completion_df.to_sql('Process_Completion', con=engine, if_exists='append',index=False,schema='Monitoring')
if rerun_bool == False:
    final_status_log = final_download_log.copy()
    temp_log = detail_log_file[['Brand_Name', 'Selected_Data_Date','Status']]
    
    final_status_log.drop_duplicates(subset=['Brand_Name', 'Selected_Data_Date'],keep='last',inplace=True)
    temp_log.drop_duplicates(subset=['Brand_Name', 'Selected_Data_Date'],keep='last',inplace=True)

    final_status_log.set_index(['Brand_Name', 'Selected_Data_Date'], inplace=True)
    temp_log.set_index(['Brand_Name', 'Selected_Data_Date'], inplace=True)

    final_status_log.update(temp_log)
    final_status_log.reset_index(inplace = True)

    final_status_log['Portal'] = 'Vendor Central'
    final_status_log['Merchant ID'] = 'Amazon'
    final_status_log['Source'] = 'amazonvscentral@vorys.com'
    
    final_status_log[['Region', 'Account Name']] = final_status_log['Brand_Name'].str.split(' - ', 1, expand= True)
    try:
        region_query = "SELECT * FROM [Monitoring].[Region_Dictionary]" #PROD Configs
        region_df = pd.read_sql(region_query, con=engine)
    except:
        region_df=pd.read_csv(region_dictionary_location)
    region_dict = pd.Series(region_df.country_name.values, index=region_df.abbreviation).to_dict()
    # region_dict = {'US':'United States','GB':'Great Britain','CA':'Canada','DE':'Germany','FR':'France'}
    final_status_log['Region'] = final_status_log['Region'].map(region_dict)
    final_status_log.drop(columns = 'Brand_Name', inplace = True)
    # final_status_log = final_status_log[['Portal', 'Merchant ID', 'Region', 'Account Name', 'Status', 'Selected Data Date', 'RPA Process Date','Report Download start time','Report Download end time', 'Source']]
    final_status_log.rename(columns = {'Region':'Regions'},inplace=True)
    final_status_log = final_status_log[['Portal', 'Merchant ID', 'Regions', 'Account Name', 'Status', 'Selected_Data_Date', 'RPA_Process_Date', 'Report_Download_start_time','Report_Download_end_time','Source']]
    final_status_log = final_status_log.astype(str)
    
    final_status_log['Selected_Data_Date'] = pd.to_datetime(final_status_log['Selected_Data_Date']).dt.date
    final_status_log['RPA_Process_Date'] = pd.to_datetime(final_status_log['RPA_Process_Date']).dt.date
    final_status_log['Report_Download_start_time'] = pd.to_datetime(final_status_log['Report_Download_start_time'])
    final_status_log['Report_Download_end_time'] = pd.to_datetime(final_status_log['Report_Download_end_time'])
    final_status_log.columns = final_status_log.columns.str.replace(' ', '_')
    final_status_log.columns = [col.upper() for col in final_status_log.columns]
    final_status_log.to_sql('RPA_Report_Download_Logs', con=engine, if_exists='append',index=False,schema='Monitoring')
    
    # Download Log Upload
    final_download_log.rename(columns={'Report_Download_start_time':'Report_Download_Start_Time','Report_Download_end_time':'Report_Download_End_Time'},inplace=True)
    final_download_log['InsertedDateTime'] = dt.now()
    final_download_log.to_sql('VC_Download_Log', con=engine, if_exists='append',index=False,schema='Monitoring')
    
    # Detail Log Upload
    detail_log_file['InsertedDateTime'] =dt.now()
    detail_log_file.to_sql('VC_Detail_Log', con=engine, if_exists='append',index=False,schema='Monitoring')
    
    # Upload Process Completion to SQL
    data = {'VM_Name':[getpass.getuser()],'Portal':['Vendor Central'],'RPA_Process_Date':[rpa_process_date_time],'Status':['Success']}
    process_completion_df = pd.DataFrame(data)
    process_completion_df.to_sql('Process_Completion', con=engine, if_exists='append',index=False,schema='Monitoring')
 
if data_upload == True:
    # Consolidated Status Log upload
    detail_log_file[consolidated_status_log.columns].to_sql('VC_Consolidated_Log', con=engine, if_exists='append',index=False,schema='Monitoring')
    consolidated_status_log = consolidated_status_log.append(detail_log_file[consolidated_status_log.columns])
    consolidated_status_log.to_csv(consolidated_status_log_file_location,index=False)
    
if rerun_bool == True:
    if getpass.getuser() == "ia_e360-rpa-prod": # Triggering Process completion python file only in master VM
        from subprocess import call
        call([master['Process Completion Check Bat file']['Path'],env_user_name,endpoint,str(Monitored_Accounts)])
if rerun_bool == False:
    if getpass.getuser() == "ia_e360-rpa-prod": # Triggering Process completion python file only in master VM
        from subprocess import call
        call([master['Process Completion Check Bat file']['Path'],env_user_name,endpoint,str(Monitored_Accounts)])        