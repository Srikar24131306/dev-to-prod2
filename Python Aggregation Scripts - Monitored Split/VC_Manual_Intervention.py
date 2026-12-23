# -*- coding: utf-8 -*-
"""
Created on Wed Sep 25 17:37:05 2024

@author: ia_e360-rpa-prod
"""

# DON'T CLOSE THIS SCRIPT UNTIL ALL STEPS ARE COMPLETED AS ALL VARIABLES WILL BE LOST

# Import all the libraries from VC Input Date Calculation

# CASE 1: Run has completed but with low success rate

df_detail = pd.read_csv('Path to the coressponding failed run detail log')
df_detail = df_detail[df_detail['Status'] != "Success"]
df_detail['Status'] = np.NaN
df_detail = df_detail[['Brand_Name', 'Status','Selected_Data_Date', 'RPA_Process_Date', 'Source','VM_Name']]
final_df = df_detail.copy()

#Filter input file for monitored asin accounts
df_monitored_acc=pd.read_csv('C:/Users/ia_e360-rpa-prod/Desktop/Amazon SC VC Business Reports/Vendor Central RPA/Data/Inputs/Monitored ASIN Account -VC.csv')
list1=list(df_monitored_acc['Brand_Name'])
df_detail=final_df[final_df['Brand_Name'].isin(list1)]

# If want to parallelize:
n = df_detail.shape[0]
df_input_dev = df_detail[n//2:]
final_df = df_detail[:n//2]
#Save with a different name in VC Brands Input date input folder and then upload this CSV file to Github Code migration repository
df_input_dev.to_csv(master['Brand input date folder']['Path'] + 'VC_Brands_Input_Date_dev.csv',index=False)


# Upload the input file for PROD:
with engine.connect() as conn:
    conn.execute("DELETE FROM Monitoring.VC_Input_File;")
final_df.to_sql('VC_Input_File', con=engine, if_exists='append',index=False,schema='Monitoring')
  
final_df = final_df[final_df['VM_Name'] == getpass.getuser()] # Don't run this in DEV2

final_df.to_csv(master['Brand input date folder']['Path'] + 'VC_Brands_Input_Date.csv',index=False)
#Comment line 116-122 in VC Input Date Calculation and run the process from orchestrator

# CASE 2: Cancelling the run in between and parallelizing remaining reports
df_data_download = pd.read_csv(r'C:/Users/ia_e360-rpa-prod/Desktop/Amazon SC VC Business Reports/Vendor Central RPA/Data/Logs/VC Data Download Logs/20250507_VC_Data_log.csv')
df_data_download = df_data_download[df_data_download['Status'] == 'Success']
df_data_download['Status'] = np.NaN
df_data_download = df_data_download[['Brand_Name', 'Status','Selected_Data_Date', 'RPA_Process_Date', 'Source','VM_Name']]

df_input = pd.read_csv(r'C:/Users/ia_e360-rpa-prod/Desktop/Amazon SC VC Business Reports/Vendor Central RPA/Data/Inputs/VC Brands Input Date/VC_Brands_Input_Date.csv')

merged = df_input.merge(df_data_download,how='left',indicator=True)

merged_left = merged[merged['_merge'] == 'left_only']
merged_both = merged[merged['_merge'] == 'both']
merged_left.drop(columns=['_merge'],inplace=True)
merged_both.drop(columns=['_merge'],inplace=True)

# Push merged both to input file SQL Table and run the refactored code and DON'T CLOSE THIS FILE AS ALL VARIABLES WILL BE LOST
# After running the refactored code proceed with below steps

n = merged_left.shape[0]
df_input_dev = merged_left[n//2:]
final_df = merged_left[:n//2]
#Save with a different name in VC Brands Input date input folder and then upload this CSV file to Github Code migration repository
df_input_dev.to_csv(master['Brand input date folder']['Path'] + 'VC_Brands_Input_Date_dev.csv',index=False)


# Upload the input file for PROD:
with engine.connect() as conn:
    conn.execute("DELETE FROM Monitoring.VC_Input_File;")
final_df.to_sql('VC_Input_File', con=engine, if_exists='append',index=False,schema='Monitoring')
  
final_df = final_df[final_df['VM_Name'] == getpass.getuser()]

final_df.to_csv(master['Brand input date folder']['Path'] + 'VC_Brands_Input_Date.csv',index=False)
#Comment line 116-122 in VC Input Date Calculation and run the process from orchestrator

# Merge Consolidated Log from DEV2 with PROD
# temp_df = pd.read_csv('Read consolidated log from DEV2')
temp_df = pd.read_csv('20250516_VC_Consolidated_log_file Dev2 2nd run.csv')

# Read consolidated log from SQL and take only those columns in consolidated_Log from DEV2
temp_df = temp_df[consolidated_status_log.columns]
# Append rows from DEV2 consolidated log to PROD Consolidated Log and save locally and upload to SQL Table
consolidated_status_log = consolidated_status_log.append(temp_df)
consolidated_status_log.to_csv(consolidated_status_log_file_location,index=False)

temp_df.to_sql('VC_Consolidated_Log', con=engine, if_exists='append',index=False,schema='Monitoring')


df_status=pd.read_csv('C:/Users/ia_e360-rpa-prod/Desktop/Amazon SC VC Business Reports/Vendor Central RPA/Data/Logs/VC Brands RPA Process Status Logs/VC Brands Consolidated Status Log.csv')
df_detail=pd.read_csv('C:/Users/ia_e360-rpa-prod/Desktop/Amazon SC VC Business Reports/Vendor Central RPA/Data/Logs/VC Brands RPA Process Status Logs/20250410_VC_Consolidated_log_file_second_run.csv')
df_detail2=df_detail[['Brand_Name', 'Status', 'Selected_Data_Date', 'RPA_Process_Date', 'ASIN_Count', 'Source', 'VM_Name']]

final_df=pd.concat([df_status,df_detail2], ignore_index=True)
with engine.connect() as conn:
    conn.execute("DELETE FROM Monitoring.VC_Consolidated_Log;")
final_df.to_sql('VC_Consolidated_Log', con=engine, if_exists='append',index=False,schema='Monitoring')
  
final_df = final_df[final_df['VM_Name'] == getpass.getuser()]

final_df.to_csv(consolidated_status_log_file_location, index = False)