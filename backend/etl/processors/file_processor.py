# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

"""File processing utilities"""

import pandas as pd
from pathlib import Path

class FileProcessor:
    """Handles file reading and basic processing"""
    
    def __init__(self):
        pass
    
    def read_file(self, file_path):
        """Read CSV or Excel file with encoding detection"""
        if file_path.suffix.lower() == '.csv':
            # Try different encodings for CSV files
            encodings_to_try = ['utf-8', 'latin-1', 'iso-8859-1', 'cp1252', 'windows-1252']
            
            last_error = None
            for encoding in encodings_to_try:
                try:
                    df = pd.read_csv(file_path, encoding=encoding)
                    print(f"  ✅ Successfully read {file_path.name} with {encoding} encoding")
                    return df
                except UnicodeDecodeError as e:
                    last_error = e
                    continue
                except Exception as e:
                    last_error = e
                    continue
            
            # If we get here, all encodings failed
            raise ValueError(f"Could not read {file_path.name} with any encoding. Last error: {last_error}")
            
        elif file_path.suffix.lower() in ['.xlsx', '.xls', '.xlsm']:
            sheets = pd.read_excel(file_path, sheet_name=None)
            non_empty = [df for df in sheets.values() if df is not None and not df.empty]
            return pd.concat(non_empty, ignore_index=True) if non_empty else pd.DataFrame()
        else:
            raise ValueError(f"Unsupported file format: {file_path.suffix}")
    
    def find_subject_column(self, df):
        """Find the subject column in dataframe"""
        for col in df.columns:
            if 'Subject Name' in str(col) or 'SUBJECT' in str(col).upper():
                return col
        return None
    
    def find_crmc_column(self, df):
        """Find CRMC ID column"""
        for col in df.columns:
            if 'crmc' in str(col).lower():
                return col
        return None
    
    def find_student_id_column(self, df):
        """Find Student ID column"""
        for col in df.columns:
            col_lower = str(col).lower()
            if 'student' in col_lower and 'id' in col_lower:
                return col
        return None
    
    def save_file(self, df, output_path, encoding='utf-8'):
        """Save dataframe to CSV with specified encoding"""
        df.to_csv(output_path, index=False, encoding=encoding)
        return output_path
    
    def detect_file_encoding(self, file_path):
        """Detect the encoding of a file by trying different encodings"""
        import chardet
        
        # Try to detect encoding using chardet
        try:
            with open(file_path, 'rb') as f:
                raw_data = f.read(10000)  # Read first 10000 bytes for detection
                result = chardet.detect(raw_data)
                return result['encoding']
        except:
            return None
