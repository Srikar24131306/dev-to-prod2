
import pandas as pd
import numpy as np
from datetime import datetime as dt
from datetime import timedelta
import re
import os
from azure.storage.blob import BlobServiceClient    
from cryptography.fernet import Fernet
from io import StringIO
import getpass
from azure.storage.blob import BlobServiceClient, BlobClient, ContainerClient
import json
import glob
from sqlalchemy import create_engine
import pyodbc
import sqlalchemy
from six.moves import urllib

# Below libraries need to be installed for fetching secrets from Azure KV
# pip install azure-identity==1.6.0
# pip install azure-keyvault-secrets==4.2.0
from azure.identity import ClientSecretCredential
from azure.keyvault.secrets import SecretClient
import win32cred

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

global MISSING_ASIN_THERSHOLD
MISSING_ASIN_THERSHOLD = 0.75

global RELEVANT_COLUMNS
global RELEVANT_COLUMNS_BETA
RELEVANT_COLUMNS = ['ordered revenue', 'ordered revenue - % of total',
        'ordered revenue - prior period', 'ordered revenue - last year',
        'ordered units', 'ordered units - % of total',
        'ordered units - prior period', 'ordered units - last year',
        'subcategory (sales rank)', 'average sales price',
        'average sales price - prior period', 'glance views',
        'change in glance view - prior period', 'change in gv last year',
        'conversion rate', 'rep oos', 'rep oos - % of total',
        'rep oos - prior period', 'lbb (price)']
RELEVANT_COLUMNS_BETA = ['ordered revenue',  'ordered units']

# Accessing SAS tokens from Azure Keyvault
clientid_cred = win32cred.CredRead(TargetName = 'KV_clientid', Type = win32cred.CRED_TYPE_GENERIC)
clientsecret_cred = win32cred.CredRead(TargetName = 'KV_clientsecret', Type = win32cred.CRED_TYPE_GENERIC)
directoryid_cred = win32cred.CredRead(TargetName = 'KV_directoryid', Type = win32cred.CRED_TYPE_GENERIC)
url_cred = win32cred.CredRead(TargetName = 'KV_uri', Type = win32cred.CRED_TYPE_GENERIC)

avcprod_secretname_cred = win32cred.CredRead(TargetName = 'AVC_PROD_Bloburl', Type = win32cred.CRED_TYPE_GENERIC)
avcuat_secretname_cred = win32cred.CredRead(TargetName = 'AVC_UAT_Bloburl', Type = win32cred.CRED_TYPE_GENERIC)
monitoredproducts_secretname_cred = win32cred.CredRead(TargetName = 'Monitored_Products_Bloburl', Type = win32cred.CRED_TYPE_GENERIC)

clientid = clientid_cred["CredentialBlob"]
clientid = clientid.decode('utf-16le')
clientsecret = clientsecret_cred["CredentialBlob"]
clientsecret = clientsecret.decode('utf-16le')
directoryid = directoryid_cred["CredentialBlob"]
directoryid = directoryid.decode('utf-16le')
url = url_cred["CredentialBlob"]
url = url.decode('utf-16le')

avcprod_secretname = avcprod_secretname_cred["CredentialBlob"]
avcprod_secretname = avcprod_secretname.decode('utf-16le')

avcuat_secretname = avcuat_secretname_cred["CredentialBlob"]
avcuat_secretname = avcuat_secretname.decode('utf-16le')

monitoredproducts_secretname = monitoredproducts_secretname_cred["CredentialBlob"]
monitoredproducts_secretname = monitoredproducts_secretname.decode('utf-16le')

credential = ClientSecretCredential(directoryid,clientid,clientsecret)
secret_client = SecretClient(vault_url = url, credential = credential)

avcprodurl_sv = secret_client.get_secret(avcprod_secretname).value
avcuaturl_sv = secret_client.get_secret(avcuat_secretname).value
monitoredproductsurl_sv = secret_client.get_secret(monitoredproducts_secretname).value


def import_monitored_asins(rpa_process_date,monitored_asins_directory):
    '''
    Parameters
    ----------
    rpa_process_date : str
        The date corresponding to the start of the RPA process run in yyyy-mm-dd format.
    monitored_asins_directory : str
        The path to save the successfully imported monitored asins file.
    Returns
    -------
    df : DataFrame
        The monitored ASINs JSON/csv file is returned as a DataFrame.
    '''
    try:    
        # Reading the monitored asins file from the blob container
        filename = "monitored_ASINs_Spreetail.json"
        avc_prod_account_url= monitoredproductsurl_sv
        blob_service_client_avc_prod = BlobServiceClient(account_url=avc_prod_account_url)
        container_client_avc_prod = blob_service_client_avc_prod.get_container_client('monitored-products')  
        blob_client = container_client_avc_prod.get_blob_client(filename)
        streamdownloader = blob_client.download_blob()
        fileReader = json.loads(streamdownloader.readall())
        df = pd.DataFrame.from_records(fileReader)
        # Renaming the columns consistent with the raw report columns
        df=df.rename(columns={'ASIN':'(Child) ASIN','REGION':'Regions','ACCOUNTNAME':'Account_name'})
        df.drop(columns=['MARKETPLACE'],inplace=True)
        # Saving a copy for future runs incase the connection to blob fails
        df.to_csv(monitored_asins_directory +"Monitored ASINs.csv")
        # df.to_csv(monitored_asins_directory+rpa_process_date.replace('-','') + '_'+"Monitored ASINs.csv")
    except:
        # Reading the last successful monitored asins file used
        df=pd.read_csv(monitored_asins_directory+"Monitored ASINs.csv")
    return df
        
def exclude_asin_check(df,row,df_exclude_asins,exclude_asin_account_list):
    
    if row['Brand_Name'] in exclude_asin_account_list:
        try:
            asins = df_exclude_asins['primary_id__C'].tolist()
            df_filtered = df[~df['ASIN'].isin(asins)]
            return df_filtered
        except:
            return df
    else:
        return df    

def filtered_asin_check(filename,row,df_monitored_asins,filter_accounts_list):
    '''
    Parameters
    ----------
    filename : str
        Filename of the raw report to be filtered.
    row : Series
        The data of the row in the input file as a Series..
    df_monitored_asins : DataFrame
        DataFrame of the monitored asins.
    filter_accounts_list : list
        ASC account name list that require Monitored ASIN filtering.
    Returns
    -------
    str
        Status of filtering as either Sucess or Failed.
    df : DataFrame
        Output Dataframe of the filtering process.
    '''
    df=pd.read_csv(filename,skiprows=[0])
    # Dictionary to map the regions available in the monitored asins file to the raw report
    region_dict = {'GB':'UK'}
    # Filtering the raw report for filter account for its region specific monitored ASINs
    if row['Brand_Name'] in filter_accounts_list:
        try:
            region = filename.split('\\')[-1].split('_')[1].split(' - ')[0].rstrip()
            if region not in df_monitored_asins.Regions.unique():
                region=region_dict[region]
                
            df_filtered = df.merge(df_monitored_asins[df_monitored_asins['Regions']==region],left_on='ASIN',
                                    right_on=['(Child) ASIN'], how='inner')
            df_filtered=df_filtered.drop(columns=['Regions','Account_name'])
            return 'Success', df_filtered
        except Exception as e:
            return 'Failed',df
    # Passing the non filter account reports
    else:
        return 'Success',df

def date_check(file_name, row):
    try:
        df_first_row = pd.read_csv(file_name,nrows=1)
        date_string = [ele for ele in df_first_row.columns.tolist() if 'Viewing' in ele ][0]
        try:
            if row['Brand_Name'].split(' - ')[0] == 'CA':
                actual_start_time =  dt.strptime(date_string.split('=')[-1].split(' - ')[0],"[%Y-%m-%d").strftime("%Y%m%d")
                actual_end_time =  dt.strptime(date_string.split('=')[-1].split(' - ')[-1],"%Y-%m-%d]").strftime("%Y%m%d")
            elif row['Brand_Name'].split(' - ')[0] == 'US':
                actual_start_time =  dt.strptime(date_string.split('=')[-1].split(' - ')[0],"[%m/%d/%y").strftime("%Y%m%d")
                actual_end_time =  dt.strptime(date_string.split('=')[-1].split(' - ')[-1],"%m/%d/%y]").strftime("%Y%m%d")
            elif row['Brand_Name'].split(' - ')[0] in ['FR','GB','DE','ES','IT','NL','SE','BE','PL']:
                actual_start_time =  dt.strptime(date_string.split('=')[-1].split(' - ')[0],"[%d/%m/%Y").strftime("%Y%m%d")
                actual_end_time =  dt.strptime(date_string.split('=')[-1].split(' - ')[-1],"%d/%m/%Y]").strftime("%Y%m%d")
            else:
                return 'Failed'
        except:
            return 'Failed'        
        if actual_start_time != actual_end_time or actual_start_time != row['Selected_Data_Date'].replace('-',''):
            return 'Failed'
        else:
            return 'Success'
    except:
        return 'Failed'

def column_manipulation(df,col_add):
    def add_spaces(col):
        return col.replace('—',' — ') if '—' in col and not col.startswith(' — ') and not col.endswith(' — ') else col
    df.columns = [add_spaces(col) for col in df.columns]
    df.rename(columns=str.lower,inplace=True)
    df.columns = df.columns.str.replace('—', '-')
    df.columns = df.columns.str.replace('–', '-')
    df.columns = df.columns.str.replace(" (%)","",regex=False)
    for index,row in col_add.iterrows():
        
        if row['Is_Present_In_Beta']=="No":
            df[row['Column_Names']]=np.nan
        if row['Name_Change']=="Yes":
          df.rename(columns={row['Beta_Names']:row['Column_Names']}, inplace=True)  
    return df
    
def column_check(df, col_match):           
    col_wo_data = df.columns[df.isnull().sum() == len(df)]
    
    old_col_list=[]
    new_col_lst=[]

    #loop through all the columns in file
    for col in df.columns:
        temp_col_list=[]
        
        #loop through all regex to find a match for column name
        for col_reg in list(col_match['Regex']):
            x=re.search(col_reg,col)
            if x:
                temp_col_list.append(col_match.loc[col_match['Regex']==col_reg,'Column_name'].iloc[0])
            else:
                pass
            
        #check if any matching regex found out
        if len(temp_col_list)>0:
            new_col_lst.append(temp_col_list[0])
            old_col_list.append(col)
            
        #if matching regex is not there append the new column and flag the issue
        elif col in  col_wo_data:
            pass
        
        else:
            pass
    #fetch matched columns    
    df=df[old_col_list]
    
    #change it to new column names
    df.columns=new_col_lst
        
    if len(list(set(new_col_lst))) == len(col_match):
        return df, 'Success'
    else:
        return df, 'Failed'


def missing_asin_check_value(row, consolidated_status_log):
    if consolidated_status_log[(consolidated_status_log['Brand_Name'] == row['Brand_Name']) & (consolidated_status_log['Status'] == 'Success')].empty:
        return 0,'Empty'
    else:
        try:
            last_successful_date = consolidated_status_log[(consolidated_status_log['Brand_Name'] == row['Brand_Name']) & (consolidated_status_log['Status'] == 'Success')].sort_values(by = ['Selected_Data_Date','RPA_Process_Date'], ascending=[False,False]).iloc[0]
            number_of_asins=last_successful_date['ASIN_Count'].astype(int)
            return number_of_asins,'Found'
        except:
            return 0,'Empty'

def missing_asin_check(row,consolidated_status_log,actual_rows,rpa_process_date):
    number_rows , file_available_flag  = missing_asin_check_value(row, consolidated_status_log)
    
    if file_available_flag == 'Empty':
        return 'Success'
    
    if file_available_flag == 'Found':
        if number_rows == 0:
            return 'Success'
        else:
            if actual_rows >= int(int(number_rows)*(MISSING_ASIN_THERSHOLD)):
               return 'Success'
            else:              
                if pd.to_datetime(row['Selected_Data_Date']) <= (pd.to_datetime(rpa_process_date) + timedelta(-6)).date():
                    return 'Success'
                else:
                    return 'Failed'
                 
def partial_data_check(df,row,rpa_process_date):
    if len(df) == 0:
        return 'Success'
        # print("Success")
    if pd.to_datetime(row['Selected_Data_Date']) <= (pd.to_datetime(rpa_process_date) + timedelta(-6)).date():
        return 'Success'
    
    if df[RELEVANT_COLUMNS_BETA].isnull().all(1).any():
        return 'Failed'
    else:
        return 'Success'

def data_aggregation(brand_input_date_file,aggregated_df,business_reports_download_folder_location,detail_log_file,col_match,col_add,consolidated_status_log,rpa_process_date,df_monitored_asins,filter_accounts_list,df_exclude_asins,exclude_asin_account_list):
    for index, row in brand_input_date_file.iterrows():
        char_remove=["\\","/",":","?","<",">","|"]
        brand_name_account=row['Brand_Name']
        for char in char_remove:
            brand_name_account = brand_name_account.replace(char,"")
        
        file_name = business_reports_download_folder_location.replace('*',row['Selected_Data_Date'].replace('-','') + '_' +brand_name_account+ '_' + row['RPA_Process_Date'].replace('-',''))    

        try:
            df = pd.read_csv(file_name,skiprows=[0])
            detail_log_file.loc[index,'Data_Downloaded'] = 'Success'
        except:
            detail_log_file.loc[index,'Data_Downloaded'] = 'Failed'
            detail_log_file.loc[index,'Status'] = 'report download failed'
            continue
        
        filtered_asin_flag,df=filtered_asin_check(file_name,row,df_monitored_asins,filter_accounts_list)
        if filtered_asin_flag == 'Success':
            detail_log_file.loc[index, 'Filtered_ASIN'] = filtered_asin_flag
        else:
            detail_log_file.loc[index,'Filtered_ASIN'] = filtered_asin_flag
            detail_log_file.loc[index,'Status'] = 'report download failed'
            continue
        
        df = exclude_asin_check(df,row,df_exclude_asins,exclude_asin_account_list)
        
        date_check_flag = date_check(file_name,row)
        if date_check_flag == 'Success':
            detail_log_file.loc[index, 'Date_Validation'] = date_check_flag
        else:
            detail_log_file.loc[index,'Date_Validation'] = date_check_flag
            detail_log_file.loc[index,'Status'] = 'report download failed'
            continue 
    
        try:
            df = df.rename(columns={'Ordered Revenue\r\n': 'Ordered Revenue'})
        except:
            pass
        df=column_manipulation(df,col_add)
        df, column_check_flag = column_check(df, col_match)
        if column_check_flag == 'Success':
            detail_log_file.loc[index, 'Columns_Validation'] = column_check_flag
        else:
            detail_log_file.loc[index,'Columns_Validation'] = column_check_flag
            detail_log_file.loc[index,'Status'] = 'report download failed'
            continue
        
        try:
            asin_count=len(df)
            detail_log_file.loc[index,'ASIN_Count']=asin_count 
        except:
            pass
        
        # Dropping ASINs with Null Ordered units and Ordered Revenue as told by selva
        df=df.dropna(subset=["ordered revenue", "ordered units"], how='all')
        df['Account Name'] = " - ".join(file_name.split('\\')[-1].split('_')[1].split(' - ')[1:])
        df['Downloaded Date'] = str(dt.strptime(str(re.split(r'[^\w]',file_name.split('\\')[-1].split('_')[2])[0]), '%Y%m%d').date())
        df['Data Start Date'] = str(dt.strptime(str(file_name.split('\\')[-1].split('_')[0]), '%Y%m%d').date())
        df['Data End Date'] = df['Data Start Date']
        df['Data Timeframe']='Daily'
        df['Region']=file_name.split('\\')[-1].split('_')[1].split(' - ')[0].rstrip()
        df['Data Source'] = 'Vendor Central'
        df['Data Pull Process'] = 'RPA'

        df['Release Date'] = np.where(df['Release Date'].astype(str)<'1900-01-01','1901-01-01',df['Release Date'])
        
        missing_asin_flag = missing_asin_check(row,consolidated_status_log,asin_count,rpa_process_date)
        if missing_asin_flag == 'Success':
            detail_log_file.loc[index, 'Missing_ASIN'] = missing_asin_flag
        else:
            detail_log_file.loc[index,'Missing_ASIN'] = missing_asin_flag
            detail_log_file.loc[index,'Status'] = 'report download failed'
            continue  
        
        
        partial_data_flag = partial_data_check(df,row,rpa_process_date)
        if partial_data_flag == 'Success':
            detail_log_file.loc[index, 'Partial_Data'] = partial_data_flag
        else:
            detail_log_file.loc[index,'Partial_Data'] = partial_data_flag
            detail_log_file.loc[index,'Status'] = 'report download failed'
            continue

        aggregated_df = pd.concat([aggregated_df,df])
    
    return aggregated_df, detail_log_file

def data_cleaning(final_df,currency_map):
    try:
        final_df = final_df.replace('—', np.nan)
        final_df=final_df.rename(columns={
            'subcategory':'Subcategory'
            })
        
        final_df['Currency'] = final_df['Region'].apply(lambda x: currency_map[x]['Currency'])
        
        final_df = final_df.reset_index(drop=True)
        
        final_df['EAN'] = final_df['EAN'].astype(str)
        final_df['UPC'] = final_df['UPC'].astype(str)
        final_df['ISBN-13'] = final_df['ISBN-13'].astype(str)
        final_df['ordered revenue'] = final_df['ordered revenue'].apply(lambda x: str(x).replace(',','').replace("$", "").replace("€","").replace("£","").replace("PLN","").replace("SEK","").replace("SEK\xa0","").replace("\xa0","").replace("(","").replace(")","")).astype(float)
        final_df["ordered revenue - % of total"]=final_df.groupby(["Account Name","Region"])["ordered revenue"].transform(lambda x:x/x.sum())
        final_df['ordered units'] = final_df['ordered units'].apply(lambda x: str(x).replace(',','').replace("$", "").replace("€","").replace("PLN","").replace("£","").replace("(","").replace(")","")).astype(float)
        final_df["ordered units - % of total"]=final_df.groupby(["Account Name","Region"])["ordered units"].transform(lambda x:x/x.sum())
        
        final_df['ordered revenue - prior period'] = final_df['ordered revenue - prior period'].str.replace('%','').str.replace(',','').astype(float) / 100.0
       
        final_df['ordered revenue - last year'] = final_df['ordered revenue - last year'].str.replace('%','').str.replace(',','').astype(float) / 100.0
        final_df['ordered units'] = final_df['ordered units'].apply(lambda x: str(x).replace(',','')).astype(float)
        final_df['ordered units - prior period'] = final_df['ordered units - prior period'].str.replace('%','').str.replace(',','').astype(float) / 100.0
        final_df['ordered units - last year'] = final_df['ordered units - last year'].str.replace('%','').str.replace(',','').astype(float) / 100.0
                    
        final_df=final_df[['asin', 'parent asin', 'EAN', 'ISBN-13', 'UPC', 'product title',
                'brand','Subcategory', 'Category', 'Binding', 'Release Date',
                'ordered revenue','Currency', 'ordered revenue - % of total',
                'ordered revenue - prior period', 'ordered revenue - last year',
                'ordered units', 'ordered units - % of total',
                'ordered units - prior period', 'ordered units - last year',
                'subcategory (sales rank)', 'average sales price',
                'average sales price - prior period', 'glance views',
                'change in glance view - prior period', 'change in gv last year',
                'conversion rate', 'rep oos', 'rep oos - % of total',
                'rep oos - prior period', 'lbb (price)', 'Account Name',
                'Downloaded Date', 'Data Start Date', 'Data End Date', 'Data Timeframe',
                'Region', 'Data Source', 'Data Pull Process'
                ]]
       
        return final_df, 'Success' 
    except:
        return final_df, 'Failed' 


def asin_duplication(final_df,detail_log_file):
    cols = final_df.columns.tolist()
    exclude_cols = ['Account Name']
    filtered_cols = [col for col in cols if col not in exclude_cols]
    dup_rows = final_df[final_df.duplicated(subset=filtered_cols,keep=False)]
    if len(dup_rows)!=0:
        dup_rows['Region - Account'] = dup_rows.apply(lambda x: x['Region']+ " - " + x['Account Name'], axis = 1)
        df_temp = dup_rows.groupby(['Data Start Date','asin'])['Region - Account'].apply(tuple).reset_index()    
        df_temp.drop(columns={'asin'},inplace=True)
        df_temp.drop_duplicates(inplace=True)
        df_temp=df_temp.reset_index(drop=True)
        
        df_to_remove = df_temp.explode('Region - Account')
        to_remove = list(set(df_to_remove[['Region - Account','Data Start Date']].apply(tuple, axis=1)))
       
        # remove reports of the illegitimate duplicate accounts
        final_df['Region - Account'] = final_df['Region']+" - "+final_df['Account Name']
        final_df = final_df[~final_df[['Region - Account','Data Start Date']].apply(tuple,axis = 1).isin(to_remove)]
        final_df.drop(columns={'Region - Account'},inplace=True)
        to_remove = pd.DataFrame(to_remove,columns=['Region - Account','Data Start Date'])
        df_temp.rename(columns = {'Region - Account': 'Account Pairs'}, inplace=True)
        
        #create dictionary with key as (brand,date) and value as failed
        failed_dict = {(row['Region - Account'],row['Data Start Date']): 'Failed' for _, row in to_remove.iterrows()}
        # update status of these records as failure in the log file
        detail_log_file['ASIN_Duplication'] = detail_log_file.apply(lambda x: failed_dict.get((x['Brand_Name'],x['Selected_Data_Date']),x['ASIN_Duplication']),axis=1)
        detail_log_file.loc[(detail_log_file['Status'].isnull()) & (detail_log_file['ASIN_Duplication'].isnull()), 'ASIN_Duplication'] = 'Success'
        failed_dict = {(row['Region - Account'],row['Data Start Date']): 'report download failed' for _, row in to_remove.iterrows()}
        detail_log_file['Status'] = detail_log_file.apply(lambda x: failed_dict.get((x['Brand_Name'],x['Selected_Data_Date']),x['Status']),axis=1)
    else:
        df_temp = pd.DataFrame()
        detail_log_file.loc[(detail_log_file['Status'].isnull()) & (detail_log_file['ASIN_Duplication'].isnull()), 'ASIN_Duplication'] = 'Success'
        
    return df_temp, final_df, detail_log_file


def sales_number_validation(final_df, detail_log_file,business_reports_download_folder_location,col_match,df_monitored_asins,filter_accounts_list,df_exclude_asins,exclude_asin_account_list):
    final_df_revenue = pd.DataFrame()
    
    aggregated_files = detail_log_file[detail_log_file['Status'].isnull()]
    for index, row in aggregated_files.iterrows():   
        char_remove=["\\","/",":","?","<",">","|"]
        brand_name_account=row['Brand_Name']
        for char in char_remove:
            brand_name_account = brand_name_account.replace(char,"")
        
        file_name = business_reports_download_folder_location.replace('*',row['Selected_Data_Date'].replace('-','') + '_' +brand_name_account+ '_' + row['RPA_Process_Date'].replace('-',''))    

    # for file in file_list:
        df = pd.read_csv(file_name,skiprows=[0])
        try:
            df = df.rename(columns={'Ordered Revenue\r\n': 'Ordered Revenue'})
        except:
            pass
        filtered_asin_flag,df=filtered_asin_check(file_name,row,df_monitored_asins,filter_accounts_list)
        df = exclude_asin_check(df,row,df_exclude_asins,exclude_asin_account_list)
        old_col_list=[]
        new_col_lst=[]
        for col in df.columns:
            temp_col_list=[]
    
            for col_reg in list(col_match['Regex']):
                x=re.search(col_reg,col)
                if x:
                    temp_col_list.append(col_match.loc[col_match['Regex']==col_reg,'Column_name'].iloc[0])
                else:
                    pass
    
            if len(temp_col_list)>0:
                new_col_lst.append(temp_col_list[0])
                old_col_list.append(col)        
        
        df=df[old_col_list]
        df.columns=new_col_lst
        
        brand = " - ".join(file_name.split('\\')[-1].split('_')[1].split(' - ')[1:])
        region = file_name.split('\\')[-1].split('_')[1].split(' - ')[0]
        df=df.dropna(subset=["ordered revenue", "ordered units"], how='all')
              
        try:
            df['ordered revenue'] = df['ordered revenue'].apply(lambda x: str(x).replace(',','').replace("$","").replace("€","").replace("PLN","").replace("SEK","").replace("SEK\xa0","").replace("\xa0","").replace("£","").replace("(","").replace(")","")).astype(float)
            df['ordered units'] = df['ordered units'].apply(lambda x: str(x).replace(',','')).astype(float)
            #### Skipping aggregation if downloaded files not have any data
            if len(df)==0:
                continue
            row_filtered = [brand, region] + [ele for ele in df[['ordered revenue', 'ordered units']].sum().tolist()]
            
            final_df_revenue = final_df_revenue.append([row_filtered], ignore_index =True)
        except:
            pass
    
    if len(final_df_revenue) != 0: 
        final_df_revenue.columns = ['Account Name','Region','ordered revenue','ordered units']
    else:
        pass
    
    if len(final_df) !=0:
        aggregated_final_df_validation = final_df.groupby(['Account Name','Region'])[['ordered revenue','ordered units']].sum()
        final_df_revenue = final_df_revenue.groupby(['Account Name','Region'])[['ordered revenue','ordered units']].sum()
    else:
        pass


    if (final_df_revenue['ordered revenue'].round(2).isin(aggregated_final_df_validation['ordered revenue'].round(2)).value_counts()[True] == 
        len(final_df_revenue)) and (final_df_revenue['ordered units'].round(2).isin(
            aggregated_final_df_validation['ordered units'].round(2)).value_counts()[True] == len(final_df_revenue)):
                return 'Success'
    else:
        return 'Failed'
                
def data_load(final_df,rpa_process_date,filter_accounts_list,data_upload):
    """
    Parameters
    ----------
    final_df : DataFrame
        The aggregated dataframe containing successfully validated reports.
    rpa_process_date : str
        The date corresponding to the start of the RPA process run in yyyy-mm-dd format.
    filter_accounts_list : list
        AVC account name list that require Monitored ASIN filtering.

    Returns
    -------
    str
        Upload status of aggregated Unfiltered json file as either Sucess or Failed.
    str
        Upload status of aggregated Filtered json file as either Sucess or Failed.
    """
    try:
        if not data_upload:
            return 'Success','Success'
        # Filtering out the successfully aggregated Filtered account reports  
        final_df['Combined_Brand_Name'] = final_df['Region'] + " - " + final_df['Account Name']
        final_df_filter_accounts=final_df[final_df['Combined_Brand_Name'].isin(filter_accounts_list)]
        # Filtering out the successfully aggregated Unfiltered account reports
        final_df=final_df[~final_df['Combined_Brand_Name'].isin(filter_accounts_list)]
        final_df_filter_accounts.drop(columns = ['Combined_Brand_Name'],inplace=True)
        final_df.drop(columns = ['Combined_Brand_Name'],inplace=True)
        now=dt.now()
        avc_uat_account_url= avcuaturl_sv
        # avc_uat_account_url='https://ec360stavcuat.blob.core.windows.net/?sv=2022-11-02&ss=b&srt=sco&sp=rwlacytfx&se=2026-02-05T04:31:21Z&st=2025-02-03T20:31:21Z&spr=https&sig=AqNxavpTE7Jn5K9pT35f1RhPhEFd17mK2OIFb2ps0EE%3D'
        blob_service_client_avc_uat = BlobServiceClient(account_url=avc_uat_account_url)
        avc_prod_account_url= avcprodurl_sv
        # avc_prod_account_url='https://ec360stavcprod.blob.core.windows.net/?sv=2022-11-02&ss=b&srt=sco&sp=rwlactfx&se=2026-02-05T04:30:20Z&st=2025-02-03T20:30:20Z&spr=https&sig=VHkRzh7Du9Ps0UAbzdq%2B4aEFW69mVBaqiq01jTPFrkY%3D'
        blob_service_client_avc_prod = BlobServiceClient(account_url=avc_prod_account_url)
        
        container_client_avc_uat = blob_service_client_avc_uat.get_container_client('vendorcentral')
        container_client_avc_prod = blob_service_client_avc_prod.get_container_client('vendorcentral')
        
        # Naming the aggregated JSON files
        file_name_vc = rpa_process_date.replace("-","") + '_AVC_Aggregated_Report'+'_h'+str(now.hour)+'m'+str(now.minute)+'s'+str(now.second)+'.json'
        file_name_vc_filter_accounts = rpa_process_date.replace("-","")+'_AVC_Aggregated_Report_Filtered_accounts'+'_h'+str(now.hour)+'m'+str(now.minute)+'s'+str(now.second)+'.json'
        
        if len(final_df)==0:
            if len(final_df_filter_accounts)!=0:
                container_client_avc_uat.upload_blob(file_name_vc_filter_accounts, final_df_filter_accounts.to_json(orient='records'), overwrite=True)
                container_client_avc_prod.upload_blob(file_name_vc_filter_accounts, final_df_filter_accounts.to_json(orient='records'), overwrite=True)
                return 'Failed','Success'
            else:
                return 'Failed','Failed'
        else:
            if len(final_df_filter_accounts)!=0:
                container_client_avc_uat.upload_blob(file_name_vc_filter_accounts, final_df_filter_accounts.to_json(orient='records'), overwrite=True)
                container_client_avc_prod.upload_blob(file_name_vc_filter_accounts, final_df_filter_accounts.to_json(orient='records'), overwrite=True)
                container_client_avc_uat.upload_blob(file_name_vc, final_df.to_json(orient='records'), overwrite=True)
                container_client_avc_prod.upload_blob(file_name_vc, final_df.to_json(orient='records'), overwrite=True)
                return 'Success','Success'
            else:
                container_client_avc_uat.upload_blob(file_name_vc, final_df.to_json(orient='records'), overwrite=True)
                container_client_avc_prod.upload_blob(file_name_vc, final_df.to_json(orient='records'), overwrite=True)
                return 'Success','Failed'
        
    except:
        return 'Failed','Failed'
