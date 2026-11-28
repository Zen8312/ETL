# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import pandas as pd
import re
from pathlib import Path
from typing import Dict, List, Any, Tuple, Optional

class StudentIDMatcher:
    """Handles student ID matching and mapping with fallback export support"""
    
    def __init__(self):
        self.id_mapping: Optional[Dict[str, Dict[str, str]]] = None
        self.reference_file: Optional[Path] = None
        self.crmc_id_column: Optional[str] = None
        self.mapping_stats: Dict[str, int] = {
            'total_reference_ids': 0,
            'unique_students': 0
        }
    
    def load_id_reference(self, reference_file: Path) -> Optional[Dict[str, Dict[str, str]]]:
        """Load student ID reference file"""
        try:
            print(f"\n📚 Loading student ID reference: {reference_file.name}")
            
            if reference_file.suffix.lower() in ['.xlsx', '.xls']:
                df = pd.read_excel(reference_file)
            elif reference_file.suffix.lower() == '.csv':
                df = pd.read_csv(reference_file)
            else:
                return None
            
            print(f"   Reference file columns: {df.columns.tolist()}")
            
            # Detect CRMC column
            crmc_id_col = None
            for col in df.columns:
                col_lower = col.lower().strip()
                if 'crmc' in col_lower and ('id' in col_lower or 'number' in col_lower):
                    crmc_id_col = col
                    break
            
            if crmc_id_col is None:
                print("   ⚠ Could not find CRMC IDNUMBER column. Using first column as ID.")
                crmc_id_col = df.columns[0]
            
            # Detect ID NUMBER column
            id_number_col = None
            for col in df.columns:
                col_lower = col.lower().strip()
                if col != crmc_id_col and 'id' in col_lower and 'number' in col_lower:
                    id_number_col = col
                    break
            
            if id_number_col is None:
                for col in df.columns:
                    col_lower = col.lower().strip()
                    if col != crmc_id_col and ('id' in col_lower or 'number' in col_lower or 'student' in col_lower):
                        id_number_col = col
                        break
            
            if id_number_col is None:
                print("   ⚠ Could not find ID NUMBER column. Using second column.")
                id_number_col = df.columns[1] if len(df.columns) > 1 else df.columns[0]
            
            # Detect names
            first_name_col = None
            middle_name_col = None
            last_name_col = None
            
            for col in df.columns:
                col_lower = col.lower().strip()
                if 'first' in col_lower and 'name' in col_lower:
                    first_name_col = col
                elif 'middle' in col_lower and 'name' in col_lower:
                    middle_name_col = col
                elif 'last' in col_lower and 'name' in col_lower:
                    last_name_col = col
                elif 'family' in col_lower and 'name' in col_lower:
                    last_name_col = col
            
            print(f"   Using columns:")
            print(f"     - CRMC ID: '{crmc_id_col}'")
            print(f"     - ID NUMBER: '{id_number_col}'")
            if first_name_col:
                print(f"     - First Name: '{first_name_col}'")
            if middle_name_col:
                print(f"     - Middle Name: '{middle_name_col}'")
            if last_name_col:
                print(f"     - Last Name: '{last_name_col}'")
            
            self.id_mapping = {}
            duplicate_count = 0
            
            for _, row in df.iterrows():
                crmc_id = str(row[crmc_id_col]).strip() if pd.notna(row[crmc_id_col]) else None
                id_number = str(row[id_number_col]).strip() if pd.notna(row[id_number_col]) else None
                
                if crmc_id and id_number and crmc_id.lower() != 'nan' and id_number.lower() != 'nan':
                    if crmc_id in self.id_mapping:
                        duplicate_count += 1
                    else:
                        self.id_mapping[crmc_id] = {
                            'ID NUMBER': id_number,
                            'First Name': str(row[first_name_col]).strip() if first_name_col and pd.notna(row[first_name_col]) else '',
                            'Middle Name': str(row[middle_name_col]).strip() if middle_name_col and pd.notna(row[middle_name_col]) else '',
                            'Last Name': str(row[last_name_col]).strip() if last_name_col and pd.notna(row[last_name_col]) else ''
                        }
            
            self.mapping_stats['total_reference_ids'] = len(self.id_mapping) if self.id_mapping else 0
            self.mapping_stats['unique_students'] = len(set(v['ID NUMBER'] for v in self.id_mapping.values())) if self.id_mapping else 0
            
            print(f"\n   ✅ Loaded {len(self.id_mapping) if self.id_mapping else 0} mappings")
            if duplicate_count > 0:
                print(f"      ⚠ Skipped {duplicate_count} duplicates")
            
            self.reference_file = reference_file
            return self.id_mapping
            
        except Exception as e:
            print(f"   ❌ Error: {e}")
            return None
    
    def _extract_column_value(self, row, field_type: str) -> str:
        """Extract column value based on field type"""
        patterns = {
            'first': ['first name', 'firstname', 'given name'],
            'middle': ['middle name', 'middlename'],
            'last': ['last name', 'surname', 'family name'],
            'contact': ['contact', 'phone', 'mobile'],
            'email': ['email']
        }
        
        for col_name in row.index:
            col_lower = col_name.lower().strip()
            for pattern in patterns.get(field_type, []):
                if pattern in col_lower:
                    val = row[col_name]
                    return str(val).strip() if pd.notna(val) else ''
        return ''
    
    def match_and_fill_student_ids(
        self,
        target_df: pd.DataFrame,
        track_unmatched: bool = False
    ) -> Tuple[pd.DataFrame, List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        
        # Check if mapping is loaded
        if self.id_mapping is None:
            print("⚠ No mapping loaded. Please load a reference file first.")
            return target_df, [], [], []
        
        df_filled = target_df.copy()
        
        # Simplified detection
        crmc_id_column = next((col for col in df_filled.columns if 'crmc' in str(col).lower()), None)
        if crmc_id_column is None:
            print("⚠ CRMC column not found in target file.")
            return df_filled, [], [], []
        
        student_id_column = next(
            (col for col in df_filled.columns if 'id' in str(col).lower() and 'crmc' not in str(col).lower()),
            None
        )
        if student_id_column is None:
            print("⚠ Student ID column not found in target file.")
            return df_filled, [], [], []
        
        # Ensure correct dtype
        df_filled[student_id_column] = df_filled[student_id_column].astype(object)
        
        matches: List[Dict[str, Any]] = []
        no_matches: List[Dict[str, Any]] = []
        unmatched_details: List[Dict[str, Any]] = []
        
        for idx, row in df_filled.iterrows():
            crmc_id = str(row[crmc_id_column]).strip() if pd.notna(row[crmc_id_column]) else None
            
            if not crmc_id or crmc_id.lower() == 'nan':
                no_matches.append({'crmc_id': crmc_id, 'status': 'empty', 'row': idx})
                continue
            
            if crmc_id in self.id_mapping:
                info = self.id_mapping[crmc_id]
                df_filled.at[idx, student_id_column] = info['ID NUMBER']
                
                matches.append({
                    'crmc_id': crmc_id,
                    'student_id': info['ID NUMBER'],
                    'status': 'matched'
                })
            else:
                no_matches.append({'crmc_id': crmc_id, 'status': 'not_found'})
                
                if track_unmatched:
                    unmatched_details.append({
                        'crmc_id': crmc_id,
                        'first_name': self._extract_column_value(row, 'first'),
                        'middle_name': self._extract_column_value(row, 'middle'),
                        'last_name': self._extract_column_value(row, 'last'),
                        'email': self._extract_column_value(row, 'email')
                    })
        
        print(f"\n✅ Matches: {len(matches)} | ❌ Unmatched: {len(no_matches)}")
        
        if track_unmatched:
            return df_filled, matches, no_matches, unmatched_details
        else:
            return df_filled, matches, no_matches, []
    
    def get_mapping_count(self) -> int:
        """Safely get the number of loaded ID mappings"""
        if self.id_mapping is not None:
            return len(self.id_mapping)
        return 0
    
    def has_mapping(self) -> bool:
        """Check if ID mapping is loaded"""
        return self.id_mapping is not None and len(self.id_mapping) > 0
