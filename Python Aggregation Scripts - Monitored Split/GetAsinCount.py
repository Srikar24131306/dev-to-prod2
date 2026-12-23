# -*- coding: utf-8 -*-
"""
Created on Tue Apr 18 05:27:27 2023

@author: dagarwal
"""

import pandas as pd
from tqdm import tqdm
import os
import getpass

df=pd.read_csv(r"C:\Users\ia_e360-rpa-prod\Desktop\Amazon SC VC Business Reports\Vendor Central RPA\Data\Logs\VC Brands RPA Process Status Logs\VC Brands Consolidated Status Log.csv")

df_latest=df[df['RPA Process Date']>="2023-03-20"]
df_latest_success=df_latest[df_latest['Status']=="Success"]
df_latest_success["ASIN Count"]=''

config = os.getenv('VC_Python_Config')
env_user_name = getpass.getuser()
env_user_name = 'C:/Users/' + env_user_name

master=pd.read_csv(config)
master['Path'] = master['Path'].apply(lambda x: env_user_name+x)
master=master.set_index('File Name').T.to_dict()

path= master['Archive directory']['Path']

for index, row in tqdm(df_latest_success.iterrows()):
    last_successful_file_location_final= ''
    
    for root, dirs, files in os.walk(path):
        name = row['Selected Data Date'].replace('-','') + '_' + row['Brand Name'] + '_' + row['RPA Process Date'].replace('-','') + '.csv'
        if name in files:
            last_successful_file_location_final = os.path.join(root, name)
    
    
    
            last_successful_file = pd.read_csv(last_successful_file_location_final,skiprows=[0])
            asin_count=len(last_successful_file)
            row['ASIN Count']=asin_count
            
df_latest_success.to_csv(r"C:\Users\ia_e360-rpa-prod\Desktop\VC_Consolidated_Latest_withASINCount.csv", index=False)                      
