import pandas as pd
import numpy as np
from datetime import datetime as dt
from datetime import timedelta
import os
import getpass
from sqlalchemy import create_engine
import pyodbc
import sqlalchemy
from six.moves import urllib
import sys
import warnings
import re
def clean(x):
    return re.sub(r'[\\/:*?"<>|]', '', str(x)).lower()
warnings.filterwarnings("ignore")

# no_day_to_skip_from_today = 4
# upload_input = True
# Monitored_Accounts = True

no_day_to_skip_from_today = int(sys.argv[1])
upload_input = sys.argv[2] == "True"
Monitored_Accounts = sys.argv[3] == "True"
print("Days Skip:",no_day_to_skip_from_today)
print("Upload Input:",upload_input)
print("Monitored Accounts:",Monitored_Accounts)

monitored_label = '_MonAcc' if Monitored_Accounts else '_NonMonAcc'

try:
    # Engine Instance to connect to SQLs
    server = os.getenv('SQL Server')
    database = os.getenv('Database')

    engine = sqlalchemy.create_engine(
                       "mssql+pyodbc:///?odbc_connect={}".format(urllib.parse.quote_plus(f"DRIVER=ODBC Driver 18 for SQL Server;SERVER={server};DATABASE={database};Authentication=ActiveDirectoryMsi;")),
                       echo=False )
     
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
    exclude_offboard_account_location=master['Offboard Account List']['Path']
    monitored_account_location=master['Monitored Account List']['Path']
      
    if getpass.getuser() == "ia_e360-rpa-prod":    # Creating a centralized input file only in master PROD VM  
        try:
            consolidated_status_log_query = "SELECT * FROM [Monitoring].[VC_Consolidated_Log]"
            consolidated_status_log = pd.read_sql(consolidated_status_log_query,con=engine)
        except:
            consolidated_status_log_file_location  = master['RPA Process Logs']['Path'] + 'VC Brands Consolidated Status Log.csv'
            consolidated_status_log = pd.read_csv(consolidated_status_log_file_location)

        try:
            brand_names_query = "SELECT * FROM [Monitoring].[VC_Brand_Names]"
            account_list = pd.read_sql(brand_names_query, con=engine)
            if account_list.shape[0] == 0:
                account_list = pd.read_csv(master['Account Names']['Path']+'Brand Names.csv')
        except:
            account_list = pd.read_csv(master['Account Names']['Path']+'Brand Names.csv')
        account_list = account_list[account_list['Brand_Name']!='US - Rapid Air']
        try:
            asin_dup_query = "SELECT * FROM [Monitoring].[VC_ASIN_Duplication]"
            asin_dup_accounts = pd.read_sql(asin_dup_query, con=engine)           
        except:
            asin_dup_accounts_location = master['ASIN Duplicacy Accounts']['Path']
            asin_dup_accounts = pd.read_excel(asin_dup_accounts_location)
        asin_dup_accounts = asin_dup_accounts[ ~((asin_dup_accounts["Superset"] == "US - RV Products, a division of Airxcel") &(asin_dup_accounts["Subset"] == "US - Maxxair Manufacturing") )].reset_index(drop=True)
        dup_account_subset_list = asin_dup_accounts.iloc[:,1:].values.flatten().tolist()
        dup_account_subset_list = [account_name for account_name in dup_account_subset_list if str(account_name)!='nan']
        
        brand_input_date = account_list.copy()
        brand_input_date.drop_duplicates(subset = ['Brand_Name','Source'],keep='first', inplace=True)
        
        no_days = 14
        # no_day_to_skip_from_today = 4#4
        dates_range = []
        for n in range(1, no_days+1):
            dates_range.append(str((dt.today() + timedelta(days = n-no_days-no_day_to_skip_from_today)).date()))
        
        dates_range = [x for x in dates_range if x> '2022-08-14']
    
        brand_input_date = brand_input_date.merge( pd.DataFrame(dates_range, columns = ['Selected_Data_Date']), how='cross')
        consolidated_status_log = consolidated_status_log.sort_values(['Status','Selected_Data_Date']).drop_duplicates(subset = ['Brand_Name','Selected_Data_Date'],keep='first')
        consolidated_status_log['Selected_Data_Date'] = consolidated_status_log['Selected_Data_Date'].astype(str)
        brand_input_date.drop(columns=['Status'], inplace=True)
        
        input_date_df = brand_input_date.merge(consolidated_status_log[['Brand_Name','Selected_Data_Date','Status']],on=['Brand_Name','Selected_Data_Date'], how='left')
       
        
        # Removing ASIN duplicate account subsets
        input_date_df = input_date_df[~input_date_df['Brand_Name'].isin(dup_account_subset_list)]
        
        
        # Deleting last 6 days for new accounts
        input_date_df['null_count'] = input_date_df['Status'].isnull().groupby([input_date_df['Brand_Name']]).transform('sum').astype(int)
        input_date_df = input_date_df[(input_date_df['null_count'] != len(dates_range)) | (input_date_df['Selected_Data_Date'] == dates_range[-1])]
        
        # when no success
        input_date_df['success_count'] = (input_date_df['Status']=='Success').groupby([input_date_df['Brand_Name']]).transform('sum').astype(int)
        input_date_df = input_date_df[(input_date_df['success_count'] != 0) | (input_date_df['Selected_Data_Date'] == dates_range[-1])]
        
        input_date_df_filtered = input_date_df[input_date_df['Status'] != 'Success']
        
        final_df = input_date_df_filtered[['Brand_Name', 'Selected_Data_Date','Source','VM_Name']]
        final_df['Status'] = np.NaN
        # final_df['RPA_Process_Date'] = '2026-08-09'
        final_df['RPA_Process_Date'] = str(dt.today().date())
        final_df = final_df[['Brand_Name', 'Status','Selected_Data_Date', 'RPA_Process_Date','Source','VM_Name']]
        final_df = final_df.sort_values(['Selected_Data_Date','Brand_Name'])
        
        final_df = final_df[final_df['Brand_Name']!= 'GB - Grande Cosmetics International B.V']
        
        brand_input_date_file_location = master['Brand input date folder']['Path'] + dt.today().strftime("%Y%m%d") + f'_VC_Brands_Input_Date{monitored_label}.csv'
        
        final_df['source_count'] = final_df['Source'].map(final_df['Source'].value_counts())
        final_df = final_df.sort_values(by=['source_count','Selected_Data_Date'], ascending=[False,True])
        
        final_df = final_df[['Brand_Name', 'Status','Selected_Data_Date', 'RPA_Process_Date', 'Source','VM_Name']]
        final_df = final_df[final_df['Selected_Data_Date'] >= '2024-09-09']
        # final_df = final_df[final_df['Selected_Date_Date']!='2026-04-15']
        
        
        # #Remove the offboarded Accounts 
        try:
            pep_server = os.getenv('PEP Server')
            pep_database = os.getenv('PEP Database')
            conn = pyodbc.connect(f"DRIVER=ODBC Driver 18 for SQL Server;SERVER={pep_server};DATABASE={pep_database};Authentication=ActiveDirectoryMsi;")
            config_query = "SELECT * FROM [Monitoring].[VW_rpaAccountNameExclusion]" 
            df_exclude_account = pd.read_sql(config_query, con=conn)
            df_exclude_account.to_csv(exclude_offboard_account_location,index=False)
            df_exclude_account=df_exclude_account[df_exclude_account['ASC_AVC']=='AVC']
            df_exclude_account['Region'] = df_exclude_account['Region'].replace('UK', 'GB')  
            df_exclude_account['ASC_AVC_Account_Name'] = df_exclude_account['Region'] + ' - ' + df_exclude_account['ASC_AVC_Account_Name']
            df_exclude_account_list=list(df_exclude_account['ASC_AVC_Account_Name'])
            final_df = final_df[~final_df['Brand_Name'].isin(df_exclude_account_list)]
            conn.close()
        except:
            df_exclude_account=pd.read_csv(exclude_offboard_account_location)
            df_exclude_account=df_exclude_account[df_exclude_account['ASC_AVC']=='AVC']
            df_exclude_account['Region'] = df_exclude_account['Region'].replace('UK', 'GB')  
            df_exclude_account['ASC_AVC_Account_Name'] = df_exclude_account['Region'] + ' - ' + df_exclude_account['ASC_AVC_Account_Name']
            df_exclude_account_list=list(df_exclude_account['ASC_AVC_Account_Name'])
            final_df = final_df[~final_df['Brand_Name'].isin(df_exclude_account_list)]

        # #Read and Filter the Monitored Accounts 
        try:
            pep_server = os.getenv('PEP Server')
            pep_database = os.getenv('PEP Database')
            conn = pyodbc.connect(f"DRIVER=ODBC Driver 18 for SQL Server;SERVER={pep_server};DATABASE={pep_database};Authentication=ActiveDirectoryMsi;")
            monitored_account_query = "SELECT * FROM [Monitoring].[sc_vc_accounts]" 
            df_monitored_account = pd.read_sql(monitored_account_query, con=conn)
            df_monitored_account=df_monitored_account[df_monitored_account['SOURCE']=='VC']
            df_monitored_account['REGION'] = df_monitored_account['REGION'].replace('UK', 'GB')  
            df_monitored_account['ACCOUNTNAME'] = df_monitored_account['REGION'] + ' - ' + df_monitored_account['ACCOUNTNAME']
            df_monitored_account.to_csv(monitored_account_location,index=False)
            df_monitored_account_list=list(df_monitored_account['ACCOUNTNAME'])
            conn.close()
        except:
            df_monitored_account=pd.read_csv(monitored_account_location)
            df_monitored_account=df_monitored_account[df_monitored_account['SOURCE']=='VC']
            df_monitored_account['Region'] = df_monitored_account['Region'].replace('UK', 'GB')  
            df_monitored_account['REGION'] = df_monitored_account['REGION'].replace('UK', 'GB')  
            # df_monitored_account['ACCOUNTNAME'] = df_monitored_account['REGION'] + ' - ' + df_monitored_account['ACCOUNTNAME']
            df_monitored_account_list=list(df_monitored_account['ACCOUNTNAME'])
            
        if Monitored_Accounts:
            clean_monitored = [clean(x) for x in df_monitored_account_list]
            final_df = final_df[final_df['Brand_Name'].apply(clean).isin(clean_monitored)]
            final_df = final_df[~(final_df['Brand_Name'] == 'US - VERSUNI USA CORPORATION')]
            final_df = final_df[~(final_df['Brand_Name'] == 'US - Rev-A-Shelf (Home)')]
            final_df = final_df[final_df['Selected_Data_Date'] > '2026-11-22']
            # final_df = final_df.head(180)

        else:
            clean_monitored = [clean(x) for x in df_monitored_account_list]
            # final_df = final_df[~final_df['Brand_Name'].apply(clean).isin(clean_monitored)]
            final_df = final_df[(~final_df['Brand_Name'].apply(clean).isin(clean_monitored)) | (final_df['Brand_Name'] == 'US - VERSUNI USA CORPORATION')]
            # final_df = final_df[final_df["Selected_Data_Date"].apply(clean).isin(["2026-08-02","2026-07-28"])]
            final_df = final_df[final_df['Selected_Data_Date'] >= '2026-12-03']
            priority_accounts = [
                  "American Covers Inc dba Handstands",
                  "Ark Naturals Company",
                  "Arlo Technologies, Inc.",
                  "Blistex, Inc",
                  "Bocce's Bakery",
                  "Chamberlain",
                  "Cosco Home and Office Products",
                  "Cotopaxi",
                  "Decopac - Toys",
                  "Dorel Home Products",
                  "Dorel Industries",
                  "Dorel Juvenile Group",
                  "Energizer Auto Sales Inc.",
                  "Energizer, LLC",
                  "Ergodyne",
                  "Essity Medical",
                  "Havaianas footwear",
                  "INGERSOLLRAND",
                  "JELMAR LLC",
                  "KT Health",
                  "Lifeproof",
                  "Motorcar Parts of America",
                  "OLIPOP, Inc.",
                  "PDI HC",
                  "PHINIA Delphi USA LLC",
                  "Rishi Tea",
                  "Science of Skincare dba Innovative Skincare",
                  "Skechers USA, Inc. Footwear (Master Account)",
                  "Skip Hop Inc",
                  "Ted Baker Watches",
                  "ThermaCELL",
                  "TOMS Shoes, LLC",
                  "TOTO USA",
              ]
            clean_priority = [clean(x) for x in priority_accounts]
             
              # "US - Blistex, Inc" / "DE - Blistex, Inc" -> "blistex, inc" (any region kept)
            account_only = final_df['Brand_Name'].str.split(' - ', n=1).str[-1].apply(clean)
             
            if len(final_df) > 200:
                print("Input rows:", len(final_df), "> 200, keeping only priority accounts")
                final_df = final_df[account_only.isin(clean_priority)]
                print("Rows after priority filter:", len(final_df))
             
                matched = set(account_only[account_only.isin(clean_priority)])
                missing = [a for a in priority_accounts if clean(a) not in matched]
                if missing:
                    print("Priority accounts not found in input:", missing)
          
            # final_df = final_df.head(7)
#             # final_df = final_df.head(6)
# final_df['Selected_Data_Date'] = '2026-12-19'
# final_df['RPA_Process_Date'] = '2026-12-22'
# final_df.to_csv("20261214 input vc.csv")
# final_df=pd.read_csv("20261214 input vc.csv")
# final_df = final_df.drop(columns=final_df.columns[0])
        #####################################################################################
        # final_df = pd.read_csv("Desktop/Amazon SC VC Business Reports/Vendor Central RPA/Data/Inputs/VC Brands Input Date/VC_Brands_Input_Date_MonAcc.csv")
        # with engine.connect() as conn:
        #     conn.execute("DELETE FROM Monitoring.VC_UiPath_Config;")
        # final_df1.to_sql('VC_UiPath_Config', con=engine, if_exists='append',index=False,schema='Monitoring')
        # config_file_query = "SELECT * FROM [Monitoring].[VC_UiPath_Config]"
        # config_file = pd.read_sql(config_file_query, con=engine)
        final_df = final_df[final_df['Selected_Data_Date'].isin(['2026-12-19'])]  
        # final_df=final_df.head(90)
        # final_df = pd.read_csv("ia_e360-rpa-prod/Desktop/20261220 VC input.csv")
        
        # final_df = final_df.drop_duplicates(subset='Brand_Name').reset_index(drop=True)
        # final_df.to_csv("ia_e360-rpa-prod/Desktop/20261220 VC input.csv", index=False)
        # brand_input_date_file['Selected_Data_Date'] = '2026-06-19'
        # final_df = pd.read_csv("Desktop/Amazon SC VC Business Reports/Vendor Central RPA/Data/Logs/VC Brands RPA Process Status Logs/VC Brands Consolidated Status Log.csv")
            # final_df.to_sql('VC_Consolidated_Log', con=engine, if_exists='append',index=False,schema='Monitoring')
# final_df  = master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}.csv'
        # final_df = pd.read_csv("Desktop\Amazon SC VC Business Reports\Vendor Central RPA\Data\Inputs\VC Brands Input Date\VC_Brands_Input_Date_MonAcc.csv")
        if upload_input:
            with engine.connect() as conn:
                conn.execute("DELETE FROM Monitoring.VC_Input_File;")
            final_df.to_sql('VC_Input_File', con=engine, if_exists='append',index=False,schema='Monitoring')
            final_df = final_df[final_df['VM_Name'] == getpass.getuser()]
            
            final_df.to_csv(master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}.csv',index=False)
    else:
        input_file_query = "SELECT * FROM [Monitoring].[VC_Input_File]"
        brand_input_date_file = pd.read_sql(input_file_query, con=engine)
        brand_input_date_file = brand_input_date_file[brand_input_date_file['VM_Name'] == getpass.getuser()]
        brand_input_date_file.to_csv(master['Brand input date folder']['Path'] + f'VC_Brands_Input_Date{monitored_label}.csv',index=False)
except:
    pass
# c2=pd.read_csv("Users/ia_e360-rpa-prod/Desktop/20261214 consvc.csv")
# with engine.connect() as conn:
    # c2.to_sql('VC_Consolidated_Log', con=engine, if_exists='append',index=False,schema='Monitoring')

# final_df.to_sql('VC_Input_File', con=engine, if_exists='append',index=False,schema='Monitoring')
# c2=pd.read_csv("Desktop/20261222 vc cons.csv")
# c2.to_csv("Desktop/20261127 vc conslog.csv")
# df = c2
# c2=df
# df = df.iloc[:, 1:]
# df.to_csv("c2", index=False)
# c2["VM_Name"] = "ia_e360-rpa-prod"
# c2=df
# print(df["ASIN_Count"].head(20))
# print(df["ASIN_Count"].dtype)
# print(df["ASIN_Count"].isna().sum())


