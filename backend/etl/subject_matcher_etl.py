# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import re
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
import json
from typing import Dict, Any, List, Tuple
from ..core.subject_normalizer import SubjectNormalizer
from ..core.student_id_matcher import StudentIDMatcher
from ..core.file_scanner import FileScanner
from ..core.data_cleaner import DataCleaner
from ..config.paths import PathConfig

class UnmatchedStudentExporter:
    """Handles exporting unmatched students to a single consolidated CSV"""
    
    def __init__(self, school_year=None):
        self.default_values = {
            'Status': 'New',
            'School Year': school_year if school_year else 'SY2025-2026',
            'Semester': 'Summer',
            'Gender': 'Male'
        }
        
        self.email_domain = '@crmc.edu.ph'
        self.all_unmatched_records = []
        self.processed_files = []
    
    def set_school_year(self, school_year):
        """Set the school year for unmatched records"""
        if school_year:
            clean_year = school_year.replace('SY', '').replace(' ', '').strip()
            formatted_year = f"SY{clean_year}"
            self.default_values['School Year'] = formatted_year
            print(f"  📅 Set school year to: {formatted_year}")
    
    def extract_school_year_from_path(self, file_path):
        """Extract school year from file path"""
        if isinstance(file_path, str):
            file_path = Path(file_path)
        
        parts = file_path.parts
        school_years_idx = None
        for i, part in enumerate(parts):
            if part.lower() == 'school_years':
                school_years_idx = i
                break
        
        if school_years_idx is not None and school_years_idx + 1 < len(parts):
            return parts[school_years_idx + 1]
        return None
    
    def extract_course_from_filename(self, filename):
        """Extract and rigidly map course from filename to the allowed system list."""
        name = filename.stem.upper() if hasattr(filename, 'stem') else str(filename).upper()
        
        # --- RIGID COURSE MAPPING ---
        if "BSBA" in name and "FM" in name: return "BSBA-FM"
        if "BSACT" in name: return "BSACT"
        if "BSA" in name: return "BSA" 
        if "BSHM" in name and "FB" in name: return "BSHM-FB"
        if "BSHM" in name: return "BSHM"
        if "BSED" in name:
            if "ENG" in name or "ENLISH" in name: return "BSED-ENGLISH"
            if "FIL" in name: return "BSED-FILIPINO"
            if "MATH" in name: return "BSED-MATHEMATICS"
            if "SCI" in name: return "BSED-SCIENCE"
            if "SOC" in name or "STUD" in name: return "BSED-SOCSTUD"
        if "BEED" in name: return "BEED"
        if "BSBM" in name: return "BSBM"
        if "BSCRIM" in name or "CRIM" in name: return "BSCRIM"
        if "BSIT" in name: return "BSIT"
        if "BSTM" in name: return "BSTM"
        if "MAED" in name and "EM" in name: return "MAEd-EM"
        if "MAED" in name and "MATH" in name: return "MAEd-Math"
        if "PSYCH" in name: return "Psychology"
            
        base_name = filename.stem if hasattr(filename, 'stem') else str(filename).replace('.csv', '').replace('.xlsx', '')
        return base_name.split(' ')[0].strip()
    
    def extract_year_from_filename(self, filename):
        """Extract year level from filename"""
        base_name = filename.stem if hasattr(filename, 'stem') else str(filename).replace('.csv', '').replace('.xlsx', '')
        base_name_upper = base_name.upper()
        
        year_mappings = {
            'FIRST': '1st Year',
            'SECOND': '2nd Year',
            'THIRD': '3rd Year',
            'FOURTH': '4th Year',
            '1ST': '1st Year',
            '2ND': '2nd Year',
            '3RD': '3rd Year',
            '4TH': '4th Year'
        }
        
        for key, value in year_mappings.items():
            if key in base_name_upper:
                return value
        return ''
    
    def format_name_for_email(self, first_name, middle_name, last_name):
        """Format name for email"""
        first_name = str(first_name).strip().lower() if first_name else ''
        middle_name = str(middle_name).strip().lower() if middle_name else ''
        last_name = str(last_name).strip().lower() if last_name else ''
        
        middle_initial = middle_name[0] if middle_name else ''
        email_username = f"{first_name}{middle_initial}{last_name}"
        email_username = re.sub(r'[^a-z0-9]', '', email_username)
        return email_username
    
    def generate_email(self, first_name, middle_name, last_name):
        """Generate email"""
        if not first_name or not last_name: return ''
        email_username = self.format_name_for_email(first_name, middle_name, last_name)
        if email_username:
            return f"{email_username}{self.email_domain}"
        return ''
    
    def format_contact_number(self, contact_number):
        """Format contact number"""
        if not contact_number or pd.isna(contact_number):
            return '09123456789'
        
        contact_str = str(contact_number).strip()
        digits_only = re.sub(r'\D', '', contact_str)
        
        if len(digits_only) == 11 and digits_only.startswith('09'):
            return digits_only
        elif len(digits_only) == 10 and digits_only.startswith('9'):
            return f'0{digits_only}'
        else:
            return '09123456789'
    
    def add_unmatched_records(self, df, filename, unmatched_records):
        """Add unmatched records to consolidated list"""
        if not unmatched_records:
            return
        
        course = self.extract_course_from_filename(filename)
        year_level = self.extract_year_from_filename(filename)
        
        school_year_from_path = self.extract_school_year_from_path(filename)
        if school_year_from_path:
            self.set_school_year(school_year_from_path)
        
        self.processed_files.append({
            'filename': filename.name,
            'course': course,
            'year_level': year_level,
            'record_count': len(unmatched_records),
            'school_year': self.default_values['School Year']
        })
        
        for record in unmatched_records:
            crmc_id = record.get('crmc_id', '')
            
            if not crmc_id or pd.isna(crmc_id) or str(crmc_id).lower() == 'nan':
                continue
            
            formatted_record = {
                'CRMC STUDENT ID': str(crmc_id).strip(),
                'First Name': record.get('first_name', ''),
                'Middle Name': record.get('middle_name', ''),
                'Last Name': record.get('last_name', ''),
                'Contact Number': self.format_contact_number(record.get('contact_number', '')),
                'Email Address': record.get('email', ''),
                'Course': course,
                'Year Level': year_level,
                'Status': self.default_values['Status'],
                'School Year': self.default_values['School Year'],
                'Semester': self.default_values['Semester'],
                'Gender': self.default_values['Gender'],
                'ID': '',
                'Date': '',
                'Birthdate': '2000-01-01'
            }
            
            if not formatted_record['Email Address']:
                formatted_record['Email Address'] = self.generate_email(
                    formatted_record['First Name'],
                    formatted_record['Middle Name'],
                    formatted_record['Last Name']
                )
            
            self.all_unmatched_records.append(formatted_record)
    
    def export_all_unmatched(self, output_dir, consolidate_by_crmc_id=True):
        """Export all unmatched students to CSV"""
        if not self.all_unmatched_records:
            print("No unmatched students to export.")
            return None
        
        export_df = pd.DataFrame(self.all_unmatched_records)
        
        original_count = len(export_df)
        if consolidate_by_crmc_id:
            export_df = export_df.drop_duplicates(subset=['CRMC STUDENT ID'], keep='first')
            duplicates_removed = original_count - len(export_df)
            if duplicates_removed > 0:
                print(f"   Removed {duplicates_removed} duplicate entries")
        
        column_order = [
            'ID', 'Date', 'Status', 'School Year', 'Semester', 
            'Year Level', 'Course', 'First Name', 'Middle Name', 
            'Last Name', 'Contact Number', 'Birthdate', 
            'Email Address', 'Gender', 'CRMC STUDENT ID'
        ]
        
        for col in column_order:
            if col not in export_df.columns:
                export_df[col] = ''
        
        export_df = export_df[column_order]
        export_df = export_df.sort_values(['Course', 'Year Level', 'Last Name', 'First Name'])
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"ALL_UNMATCHED_STUDENTS_{timestamp}.csv"
        
        export_df.to_csv(output_file, index=False, encoding='utf-8-sig')
        
        print(f"\n{'='*60}")
        print("UNMATCHED STUDENTS SUMMARY")
        print(f"{'='*60}")
        print(f"Total records collected: {original_count}")
        if consolidate_by_crmc_id:
            print(f"Records after deduplication: {len(export_df)}")
        print(f"Files processed: {len(self.processed_files)}")
        
        if self.processed_files:
            school_years_used = set()
            for file_info in self.processed_files:
                if 'school_year' in file_info:
                    school_years_used.add(file_info['school_year'])
            if school_years_used:
                print(f"School Years used: {', '.join(sorted(school_years_used))}")
            else:
                print(f"School Year used: {self.default_values['School Year']}")
        else:
            print(f"School Year used: {self.default_values['School Year']}")
        
        print(f"\n✅ Consolidated export saved to: {output_file.name}")
        print(f"{'='*60}")
        
        return output_file
    
    def reset(self):
        """Reset the collector"""
        self.all_unmatched_records = []
        self.processed_files = []


class SubjectMatcherETL:
    """Main ETL class for subject matching and student ID filling"""
    
    def __init__(self):
        self.normalizer = SubjectNormalizer()
        self.id_matcher = StudentIDMatcher()
        self.scanner = FileScanner()
        self.reference_file = None
        self.id_reference_file = None
        self.unmatched_exporter = None
        self.current_school_year = None
        
        # Detailed tracking for better reporting
        self.detailed_unmatched_subjects = []
        self.detailed_unmatched_students = []
        self.failed_files = []
        self.reference_files_used = []
        self.missing_reference_files = []
        
        self.processing_stats = {
            'total_files': 0, 'successful': 0, 'failed': 0,
            'total_rows': 0, 'matched_rows': 0, 'unmatched_rows': 0,
            'unmatched_subjects': set(), 'id_matches': 0, 'id_no_matches': 0
        }
    
    def select_reference_file(self, subject_ref_path, department, specialization=None):
        if not subject_ref_path.exists(): return None
        ref_files = list(subject_ref_path.glob('*.xlsx')) + list(subject_ref_path.glob('*.csv'))
        if not ref_files: return None
        
        target_program = specialization if specialization and specialization != department else department
        
        while True:
            try:
                choice = input(f"\nSelect reference file (1-{len(ref_files)}): ").strip()
                if choice == "":
                    return self._auto_select_reference(ref_files, department, specialization, target_program)
                choice = int(choice)
                if 1 <= choice <= len(ref_files):
                    return ref_files[choice - 1]
            except ValueError:
                pass
    
    def _auto_select_reference(self, ref_files, department, specialization, target_program):
        best_match = None
        best_score = 0
        for ref_file in ref_files:
            ref_name = ref_file.stem.upper()
            score = 0
            if target_program.upper() in ref_name: score += 50
            if department.upper() in ref_name: score += 20
            if '2021-2022' in ref_name or '2022-2023' in ref_name: score += 10
            if 'PROSPECTUS' in ref_name: score += 5
            if score > best_score:
                best_score = score
                best_match = ref_file
        
        if best_match and best_score > 0: return best_match
        else: return ref_files[0]
    
    def select_id_reference_file(self, id_number_path, department, specialization=None):
        if not id_number_path.exists(): return None
        ref_files = list(id_number_path.glob('*.xlsx')) + list(id_number_path.glob('*.csv'))
        if not ref_files: return None
        
        while True:
            try:
                choice = input(f"\nSelect ID reference file (0-{len(ref_files)}): ").strip()
                if choice == "0": return None
                choice = int(choice)
                if 1 <= choice <= len(ref_files): return ref_files[choice - 1]
            except ValueError:
                pass
    
    def _parse_form_xix_dataframe(self, input_file: Path) -> pd.DataFrame:
        """
        Parse raw Form XIX promotional list sheets (stacked student/subject layout)
        into a standardized flat DataFrame ready for Subject Matching and Student ID Matching.
        """
        if input_file.suffix.lower() == '.csv':
            raw_sheets = None
            for enc in ['utf-8-sig', 'utf-8', 'latin-1', 'iso-8859-1', 'cp1252']:
                try:
                    raw_sheets = {'Sheet1': pd.read_csv(input_file, header=None, encoding=enc)}
                    break
                except (UnicodeDecodeError, UnicodeError):
                    continue
            if raw_sheets is None:
                return pd.DataFrame()
        else:
            raw_sheets = pd.read_excel(input_file, sheet_name=None, header=None)

        extracted_rows = []
        for _, raw_df in raw_sheets.items():
            if raw_df is None or raw_df.empty:
                continue

            current_student_id = None
            current_student_parsed = None
            row_count = len(raw_df)

            for i in range(row_count):
                row = raw_df.iloc[i]
                if len(row) > 3 and pd.notna(row.iloc[3]) and i > 0:
                    cell_value = str(row.iloc[3]).strip()
                    cell_clean = re.sub(r'\.0$', '', cell_value)
                    if re.match(r'^[\d\-]+$', cell_clean) and len(cell_clean) >= 4:
                        prev_row = raw_df.iloc[i - 1]
                        if len(prev_row) > 3 and pd.notna(prev_row.iloc[3]):
                            student_name = str(prev_row.iloc[3]).strip()
                            current_student_id = cell_clean
                            current_student_parsed = DataCleaner.parse_student_name(student_name)

                subject_val = row.iloc[9] if len(row) > 9 and pd.notna(row.iloc[9]) else None
                if subject_val is not None and current_student_id and current_student_parsed:
                    raw_subject = str(subject_val).strip()
                    if not raw_subject or raw_subject.upper() in ('SUBJECT', 'SUBJECTS', 'TOTAL', 'TOTAL UNITS'):
                        continue
                    grade_val = row.iloc[12] if len(row) > 12 else None
                    units_val = row.iloc[14] if len(row) > 14 else None

                    extracted_rows.append({
                        'Student ID': '',
                        'CRMC STUDENT ID': current_student_id,
                        'First Name': current_student_parsed.get('first_name', ''),
                        'Middle Name': current_student_parsed.get('middle_name', ''),
                        'Last Name': current_student_parsed.get('last_name', ''),
                        'Subject Name': raw_subject,
                        'Grade': DataCleaner.format_grade(grade_val),
                        'Units': DataCleaner.format_units(units_val),
                        'Quarter': 'Average',
                    })

        return pd.DataFrame(extracted_rows)

    def _find_subject_column(self, df: pd.DataFrame):
        """Find subject code/name column in a flat DataFrame."""
        for col in df.columns:
            col_str = str(col).strip()
            col_up = col_str.upper()
            if 'Subject Name' in col_str or 'SUBJECT' in col_up or col_up in ('SUBJECTID', 'SUBJ', 'SUBJ CODE', 'SUBJECT CODE'):
                return col
        return None

    def process_file(self, input_file, reference_df, output_dir, apply_id_matching=True):
        try:
            if self.unmatched_exporter is None:
                school_year = self.current_school_year if self.current_school_year else 'SY2025-2026'
                self.unmatched_exporter = UnmatchedStudentExporter(school_year=school_year)
            
            if input_file.suffix.lower() == '.csv':
                encodings = ['utf-8-sig', 'utf-8', 'latin-1', 'iso-8859-1', 'cp1252', 'utf-16']
                df = None
                for encoding in encodings:
                    try:
                        df = pd.read_csv(input_file, encoding=encoding)
                        break
                    except (UnicodeDecodeError, UnicodeError):
                        continue
                if df is None:
                    raise ValueError(f"Could not read {input_file.name} with any common encoding")
            else:
                sheets = pd.read_excel(input_file, sheet_name=None)
                non_empty = [s for s in sheets.values() if s is not None and not s.empty]
                df = pd.concat(non_empty, ignore_index=True) if non_empty else pd.DataFrame()
            
            # Normalize column names to strings so numeric headers never crash .upper()
            df.columns = [str(col) for col in df.columns]

            subject_col = self._find_subject_column(df)

            # Auto-detect & extract raw Form XIX promotional lists when no flat Subject header is present
            if not subject_col:
                form_xix_df = self._parse_form_xix_dataframe(input_file)
                if not form_xix_df.empty:
                    df = form_xix_df
                    subject_col = self._find_subject_column(df)
                else:
                    cols_preview = ", ".join(df.columns.tolist()[:8])
                    raise ValueError(
                        f"No subject column found in {input_file.name} "
                        f"(detected columns: {cols_preview or 'None'}). "
                        f"Expected a 'Subject Name'/'Subject' column or a valid Form XIX promotional list."
                    )

            original_rows = len(df)
            self.processing_stats['total_rows'] += original_rows
            
            # --- START DATA CLEANING & ID IMPUTATION ---
            id_cols = [col for col in df.columns if 'ID' in str(col).upper()]
            # Prefer CRMC ID column for imputation if present, otherwise first ID column
            crmc_cols = [col for col in id_cols if 'CRMC' in str(col).upper()]
            id_col = crmc_cols[0] if crmc_cols else (id_cols[0] if id_cols else None)
            
            fn_cols = [col for col in df.columns if 'FIRST' in str(col).upper() and 'NAME' in str(col).upper()]
            ln_cols = [col for col in df.columns if 'LAST' in str(col).upper() and 'NAME' in str(col).upper()]
            fn_col = fn_cols[0] if fn_cols else ('First Name' if 'First Name' in df.columns else None)
            ln_col = ln_cols[0] if ln_cols else ('Last Name' if 'Last Name' in df.columns else None)

            if id_col:
                # Cast to object so pandas 2.x/3.x never raises strict dtype assignment errors
                df[id_col] = df[id_col].astype(object)
                # Remove '.0' suffixes caused by Excel float conversions
                cleaned_ids = df[id_col].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
                cleaned_ids = cleaned_ids.replace(['nan', 'NaN', 'None', '<NA>', ''], pd.NA)
                df[id_col] = cleaned_ids.astype(object)

                # Impute missing IDs by matching First and Last Name within the same dataset
                if fn_col and ln_col:
                    valid_rows = df.dropna(subset=[id_col])
                    if not valid_rows.empty:
                        name_id_map = {}
                        for _, row in valid_rows.iterrows():
                            fn = str(row[fn_col]).strip().upper()
                            ln = str(row[ln_col]).strip().upper()
                            if fn not in ['NAN', 'NONE', '<NA>', ''] and ln not in ['NAN', 'NONE', '<NA>', '']:
                                name_key = f"{fn}_{ln}"
                                if name_key not in name_id_map:
                                    name_id_map[name_key] = row[id_col]
                        
                        missing_id_mask = df[id_col].isna()
                        for idx in df[missing_id_mask].index:
                            fn = str(df.at[idx, fn_col]).strip().upper()
                            ln = str(df.at[idx, ln_col]).strip().upper()
                            name_key = f"{fn}_{ln}"
                            if name_key in name_id_map:
                                df.at[idx, id_col] = name_id_map[name_key]
            # --- END DATA CLEANING & ID IMPUTATION ---

            # Ensure subject_col has object dtype for safe string assignment across pandas versions
            df[subject_col] = df[subject_col].astype(object)

            unmatched_mask = []
            unmatched_subjects_list = []
            matched_count = 0
            unmatched_count = 0
            
            for idx, subject in enumerate(df[subject_col]):
                if pd.isna(subject):
                    unmatched_mask.append(False)
                    continue
                    
                subject_str = str(subject).strip()
                if not subject_str:
                    unmatched_mask.append(False)
                    continue
                normalized = self.normalizer.normalize_code(subject_str)
                
                if normalized in self.normalizer.subject_mappings:
                    subject_name = self.normalizer.subject_mappings[normalized]
                    df.at[idx, subject_col] = f"{normalized.upper()}/{subject_name.upper()}"
                    matched_count += 1
                    unmatched_mask.append(False)
                else:
                    best_match, best_name, score = self.normalizer.find_best_match(subject_str)
                    if best_name:
                        df.at[idx, subject_col] = f"{best_match.upper()}/{best_name.upper()}"
                        matched_count += 1
                        unmatched_mask.append(False)
                    else:
                        unmatched_subjects_list.append(subject_str)
                        self.detailed_unmatched_subjects.append({'file': input_file.name, 'subject': subject_str})
                        unmatched_count += 1
                        unmatched_mask.append(True)
            
            self.processing_stats['matched_rows'] += matched_count
            self.processing_stats['unmatched_rows'] += unmatched_count
            for subject in unmatched_subjects_list:
                self.processing_stats['unmatched_subjects'].add(subject)
            
            unmatched_df = df[unmatched_mask].copy() if any(unmatched_mask) else pd.DataFrame()
            matched_df = df[~pd.Series(unmatched_mask, index=df.index)].copy() if any(unmatched_mask) else df.copy()
            
            id_matches = []
            id_no_matches = []
            unmatched_students_details = []
            
            if apply_id_matching and self.id_matcher.id_mapping is not None and not matched_df.empty:
                matched_df, id_matches, id_no_matches, unmatched_students_details = self.id_matcher.match_and_fill_student_ids(
                    matched_df, track_unmatched=True
                )
                self.processing_stats['id_matches'] += len(id_matches)
                self.processing_stats['id_no_matches'] += len(id_no_matches)
                
                if unmatched_students_details:
                    for detail in unmatched_students_details:
                        detail['file'] = input_file.name
                        self.detailed_unmatched_students.append(detail)
                        
                    if self.unmatched_exporter is not None:
                        try:
                            self.unmatched_exporter.add_unmatched_records(
                                matched_df, input_file, unmatched_students_details
                            )
                        except Exception as e:
                            pass
            
            if 'Description' in matched_df.columns:
                matched_df = matched_df.drop('Description', axis=1)
            if not unmatched_df.empty and 'Description' in unmatched_df.columns:
                unmatched_df = unmatched_df.drop('Description', axis=1)
            
            df_avg = pd.DataFrame()
            df_final = pd.DataFrame()
            
            if not matched_df.empty:
                if 'Quarter' in matched_df.columns:
                    matched_df['Quarter'] = matched_df['Quarter'].astype(str).str.strip()
                    df_avg = matched_df[matched_df['Quarter'] == 'Average'].copy()
                    df_final = matched_df.copy()
                    df_final['Quarter'] = 'Final'
                else:
                    df_avg = matched_df.copy()
                    df_final = matched_df.copy()
                    if 'Quarter' not in df_avg.columns:
                        df_avg['Quarter'] = 'Average'
                        df_final['Quarter'] = 'Final'
            
            base_name = input_file.stem
            
            if not df_avg.empty:
                avg_output = output_dir / f"{base_name}_AVERAGE.csv"
                df_avg.to_csv(avg_output, index=False, encoding='utf-8-sig')
            
            if not df_final.empty:
                final_output = output_dir / f"{base_name}_FINAL.csv"
                df_final.to_csv(final_output, index=False, encoding='utf-8-sig')
            
            if not unmatched_df.empty:
                if 'Quarter' not in unmatched_df.columns:
                    unmatched_df['Quarter'] = 'Unmatched'
                unmatched_output = output_dir / f"{base_name}_UNMATCHED_SUBJECTS.csv"
                unmatched_df.to_csv(unmatched_output, index=False, encoding='utf-8-sig')
            
            self.processing_stats['successful'] += 1
            return True, len(df_avg), len(df_final), unmatched_subjects_list, id_matches, id_no_matches, len(unmatched_df)
            
        except Exception as e:
            self.processing_stats['failed'] += 1
            self.failed_files.append({'file': input_file.name, 'error': str(e)})
            return False, 0, 0, [str(e)], [], [], 0
    
# Add 'username' as a parameter with a default fallback
    def run_etl(self, selections: Dict[str, Any], paths: PathConfig, username: str = "default_user"):
        school_year = selections['school_year']
        semester = selections['semester']
        department = selections['department']
        specialization = selections.get('specialization')
        bulk_mode = selections.get('bulk_mode', False)
        
        self.current_school_year = school_year
        clean_school_year = school_year.replace('SY', '').replace(' ', '').strip()
        formatted_school_year = f"SY{clean_school_year}"
        
        self.unmatched_exporter = UnmatchedStudentExporter(school_year=formatted_school_year)
        
        self.detailed_unmatched_subjects = []
        self.detailed_unmatched_students = []
        self.failed_files = []
        self.reference_files_used = []
        self.missing_reference_files = []
        
        self.processing_stats = {
            'total_files': 0, 'successful': 0, 'failed': 0,
            'total_rows': 0, 'matched_rows': 0, 'unmatched_rows': 0,
            'unmatched_subjects': set(), 'id_matches': 0, 'id_no_matches': 0
        }
        self.unmatched_exporter.reset()
        
        files = self.scanner.get_files_to_process(paths.SCHOOL_YEARS_PATH, school_year, semester, department, specialization, bulk_mode)
        if not files: return None
        self.processing_stats['total_files'] = len(files)
        
        self.reference_file = self.select_reference_file(paths.SUBJECT_REF_PATH, department, specialization)
        if not self.reference_file: return None
        
        reference_df = self.normalizer.load_reference_subjects(self.reference_file)
        if reference_df is None: return None
        
        apply_id_matching = input("Apply student ID matching? (y/n): ").lower() == 'y'
        if apply_id_matching:
            self.id_reference_file = self.select_id_reference_file(paths.ID_NUMBER_PATH, department, specialization)
            if self.id_reference_file:
                self.id_matcher.load_id_reference(self.id_reference_file)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if specialization and specialization != department:
            folder_name = f"{school_year}_{semester}_{department}_{specialization}_{timestamp}"
        else:
            folder_name = f"{school_year}_{semester}_{department}_{timestamp}"
            
        # ✅ CRITICAL CHANGE: Route to processed/{username}/{folder_name}
        output_dir = paths.PROCESSED_PATH / username / folder_name
        output_dir.mkdir(parents=True, exist_ok=True)
        
        all_unmatched, total_id_matches, total_id_no_matches, total_unmatched_rows = [], 0, 0, 0
        for i, file in enumerate(files, 1):
            success, avg_count, final_count, unmatched, id_matches, id_no_matches, unmatched_rows = self.process_file(
                file, reference_df, output_dir, apply_id_matching
            )
            if success:
                if unmatched: all_unmatched.extend(unmatched)
                if id_matches: total_id_matches += len(id_matches)
                if id_no_matches: total_id_no_matches += len(id_no_matches)
                if unmatched_rows: total_unmatched_rows += unmatched_rows
        
        if self.unmatched_exporter and self.unmatched_exporter.all_unmatched_records:
            self.unmatched_exporter.export_all_unmatched(output_dir)
        
        self.normalizer.save_learned_memory()
        self.generate_report(output_dir, all_unmatched, total_id_matches, total_id_no_matches, total_unmatched_rows)
        return output_dir
    

    def generate_report(self, output_dir, unmatched, id_matches=0, id_no_matches=0, unmatched_rows=0):
        report = []
        report.append("=" * 80)
        report.append("SUBJECT MATCHER ETL - DETAILED PROCESSING REPORT")
        report.append("System Developer: Zino")
        report.append("=" * 80)
        report.append(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        unique_refs_used = []
        for r in self.reference_files_used:
            if r and r not in unique_refs_used:
                unique_refs_used.append(r)
        if not unique_refs_used and self.reference_file:
            unique_refs_used.append(self.reference_file.name)

        if unique_refs_used:
            report.append(f"Subject Reference File(s): {', '.join(unique_refs_used)}")
        else:
            report.append(
                "Subject Reference File: NO Subject Reference Detected. "
                "Upload or rename the Subject Reference file based on the needed data and format "
                "(e.g., 'BSA 2025-2026.csv', 'BSIT 2025-2026.csv', 'BSBA-FM 2025-2026.csv')."
            )

        if self.id_reference_file:
            report.append(f"Student ID Reference File: {self.id_reference_file.name}")
        report.append("-" * 80)
        
        # Overview Stats
        report.append("📊 OVERALL STATISTICS:")
        report.append(f"   Total Files Processed: {self.processing_stats['total_files']}")
        report.append(f"   Successful: {self.processing_stats['successful']} | Failed: {self.processing_stats['failed']}")
        report.append(f"   Total Rows Scanned: {self.processing_stats['total_rows']}")
        report.append(f"   Subject Matched Rows: {self.processing_stats['matched_rows']}")
        report.append(f"   Subject Unmatched Rows: {self.processing_stats['unmatched_rows']}")
        
        if self.id_reference_file:
            report.append(f"   Student ID Matches: {id_matches}")
            report.append(f"   Student ID Unmatched: {id_no_matches}")

        if self.missing_reference_files:
            report.append("\n" + "=" * 80)
            report.append("⚠️ MISSING SUBJECT REFERENCE NOTICE")
            report.append("=" * 80)
            report.append(
                "   NO Subject Reference Detected for the following file(s).\n"
                "   Upload or rename the file in 'Upload File -> Subject Reference' based on the\n"
                "   needed course/program and School Year format (e.g., 'COURSE YYYY-YYYY.csv'):"
            )
            for item in self.missing_reference_files:
                detected_label = item.get('detected') or item.get('folder') or 'UNKNOWN_COURSE'
                report.append(
                    f"   ⚠️ {item.get('file', 'Unknown')} "
                    f"(Detected Course/Folder: {detected_label} -> Expected e.g. '{detected_label} 2025-2026.csv')"
                )

        if self.failed_files:
            report.append("\n" + "=" * 80)
            report.append("❌ FAILED FILES & ERROR DETAILS")
            report.append("=" * 80)
            for fail in self.failed_files:
                report.append(f"\n📄 File: {fail.get('file', 'Unknown')}")
                report.append(f"   ❌ Reason: {fail.get('error', 'Unknown error')}")

        report.append("\n" + "=" * 80)
        report.append("⚠️ DETAILED UNMATCHED SUBJECTS (Grouped by File)")
        report.append("=" * 80)
        
        if self.processing_stats['successful'] == 0:
            report.append("\n   ❌ No files were successfully processed. Review the FAILED FILES section above.")
        elif not unique_refs_used and not self.detailed_unmatched_subjects:
            report.append(
                "\n   ⚠️ NO Subject Reference Detected. Upload or rename the Subject Reference file "
                "based on the needed data and format."
            )
        elif self.detailed_unmatched_subjects:
            file_groups = {}
            for item in self.detailed_unmatched_subjects:
                f_name = item['file']
                subj = item['subject']
                if f_name not in file_groups:
                    file_groups[f_name] = set()
                file_groups[f_name].add(subj)
                
            for f_name, subjects in file_groups.items():
                report.append(f"\n📄 File: {f_name}")
                for subj in sorted(subjects):
                    report.append(f"   ❌ {subj}")
        else:
            report.append("\n   ✅ All subjects matched perfectly across all processed files.")

        if self.id_reference_file:
            report.append("\n" + "=" * 80)
            report.append("⚠️ DETAILED UNMATCHED STUDENT IDs (Grouped by File)")
            report.append("=" * 80)
            if self.processing_stats['successful'] == 0:
                report.append("\n   ❌ No files were successfully processed. Student ID matching did not run.")
            elif self.detailed_unmatched_students:
                report.append("Possible Diagnostics / Issues:")
                report.append(" - 'Missing ID': The ID column was entirely blank in the source file.")
                report.append(" - 'Not in Reference': ID was present (or name found), but could not be matched against reference database.\n")
                
                student_file_groups = {}
                for student in self.detailed_unmatched_students:
                    f_name = student.get('file', 'Unknown')
                    if f_name not in student_file_groups:
                        student_file_groups[f_name] = []
                    student_file_groups[f_name].append(student)
                
                for f_name, students in student_file_groups.items():
                    report.append(f"\n📄 File: {f_name}")
                    seen_students = set()
                    for st in students:
                        fn = st.get('first_name', '')
                        ln = st.get('last_name', '')
                        crmc_id = str(st.get('crmc_id', '')).strip()
                        if crmc_id == 'nan': crmc_id = ''
                        
                        key = f"{fn}_{ln}_{crmc_id}"
                        if key not in seen_students:
                            seen_students.add(key)
                            issue = "Missing ID" if not crmc_id else "Not in Reference"
                            display_id = crmc_id if crmc_id else "[BLANK]"
                            report.append(f"   👤 {ln}, {fn} | ID: {display_id} | Issue: {issue}")
            elif id_matches == 0 and self.processing_stats['matched_rows'] == 0:
                report.append("\n   ⚠️ Student ID matching did not run because 0 subject rows were matched.")
            else:
                report.append("\n   ✅ All student IDs matched successfully.")

        report.append("\n" + "=" * 80)
        report.append("END OF REPORT")
        report.append("=" * 80)
        
        report_file = output_dir / 'processing_report.txt'
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(report))
        
        return report
