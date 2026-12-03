# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import pandas as pd
import re
import os
from pathlib import Path
from datetime import datetime
from backend.config.paths import PathConfig
from backend.core.subject_normalizer import SubjectNormalizer
from backend.core.data_cleaner import DataCleaner

class LegacyETLProcessor:
    def __init__(self):
        self.paths = PathConfig()
        self.normalizer = SubjectNormalizer()
        
    def extract_metadata_from_path(self, file_path):
        rel_path = os.path.relpath(file_path, self.paths.SCHOOL_YEARS_PATH)
        parts = Path(rel_path).parts
        
        metadata = {'School Year': '', 'SYFrom': 0, 'SYTo': 0, 'Semester': '', 'Department': '', 'Course': ''}
        if len(parts) < 3: return metadata 
            
        sy_match = re.search(r'SY\s+(\d{4})-(\d{4})', parts[0], re.IGNORECASE)
        if sy_match:
            metadata['SYFrom'] = int(sy_match.group(1))
            metadata['SYTo'] = int(sy_match.group(2))
            metadata['School Year'] = f"AY{metadata['SYFrom']}-{metadata['SYTo']}"
        else:
            metadata['School Year'] = parts[0]
            
        sem_folder = parts[1].upper()
        if "FIRST" in sem_folder or "1ST" in sem_folder: metadata['Semester'] = "1st Semester"
        elif "SECOND" in sem_folder or "2ND" in sem_folder: metadata['Semester'] = "2nd Semester"
        elif "SUMMER" in sem_folder: metadata['Semester'] = "Summer"
        else: metadata['Semester'] = parts[1]
            
        dept_folder = parts[2].upper()
        dept_map = {
            "CCS": "College of Computer Studies", "PSYCHOLOGY": "Psychology Program",
            "CTE": "College of Teacher Education", "CJE": "Criminal Justice Education",
            "CBE": "College of Business Education"
        }
        metadata['Department'] = dept_map.get(dept_folder, dept_folder)
        
        raw_course = parts[3] if len(parts) > 4 else ""
        if not raw_course:
            default_courses = {"CCS": "BSIT", "PSYCHOLOGY": "Psychology", "CJE": "BSCRIM"}
            raw_course = default_courses.get(dept_folder, "")
            
        course_upper = raw_course.upper()
        if course_upper == "BSHM-GENERAL": metadata['Course'] = "BSHM"
        elif course_upper == "BSED-SOCIAL STUDIES": metadata['Course'] = "BSED-SOCSTUD"
        else: metadata['Course'] = raw_course
            
        return metadata

    def _extract_course_from_ref_name(self, filename: str) -> str:
        name = Path(filename).stem.upper()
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
        match = re.search(r'^(.*?)[-\s]*20\d{2}', name)
        return match.group(1).strip(' -') if match else name.split(' ')[0].strip(' -')

    def _load_ref_file_as_dict(self, ref_path: Path):
        if ref_path.suffix.lower() in ['.xlsx', '.xls']:
            ref_df = pd.read_excel(ref_path)
        else:
            ref_df = pd.read_csv(ref_path)
        if 'Subject Code' in ref_df.columns and 'Subject Desc' in ref_df.columns:
            code_col, desc_col = 'Subject Code', 'Subject Desc'
        elif len(ref_df.columns) >= 2:
            code_col, desc_col = ref_df.columns[0], ref_df.columns[1]
        else:
            return {}
        cleaned = ref_df.dropna(subset=[code_col])
        return dict(zip(
            cleaned[code_col].astype(str).str.strip().apply(self.normalizer.normalize_code),
            cleaned[desc_col].fillna("").astype(str).str.strip()
        ))

    def auto_detect_reference_filename(self, course, sy_folder):
        if not course: return None
        match = re.search(r'\d{4}', sy_folder)
        target_year = int(match.group()) if match else 9999
        valid_files = []
        
        if self.paths.SUBJECT_REF_PATH.exists():
            for f in os.listdir(self.paths.SUBJECT_REF_PATH):
                if not f.lower().endswith(('.csv', '.xlsx', '.xls')): continue
                ref_course = self._extract_course_from_ref_name(f)
                if ref_course.upper() == course.upper():
                    ym = re.search(r'(\d{4})-\d{4}', f)
                    ref_year = int(ym.group(1)) if ym else 0
                    if ref_year <= target_year:
                        valid_files.append((ref_year, f))
                    else:
                        valid_files.append((0, f))
                        
        if valid_files:
            valid_files.sort(reverse=True)
            return valid_files[0][1]
        return None

    def auto_detect_reference(self, course, sy_folder):
        ref_filename = self.auto_detect_reference_filename(course, sy_folder)
        if ref_filename:
            ref_path = self.paths.SUBJECT_REF_PATH / ref_filename
            try:
                return self._load_ref_file_as_dict(ref_path), ref_filename
            except Exception:
                return {}, f"{ref_filename} (Load Failed)"
        return {}, (
            f"NO Subject Reference Detected for '{course or 'Unknown'}' — "
            f"Upload or rename the Subject Reference file based on the needed data and format "
            f"(e.g., '{course or 'COURSE'} 2025-2026.csv')"
        )

    def load_explicit_reference(self, ref_path):
        if not ref_path or not os.path.exists(ref_path): return None
        try:
            return self._load_ref_file_as_dict(Path(ref_path))
        except Exception:
            return None

    def generate_processing_report(self, output_dir, log_data, total_rows, total_unique_students, total_files, successful_files, failed_files, metadata_warnings, target_string, ref_strategy, unmatched_tracker):
        report_path = output_dir / "processing_report.txt"
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        total_unmatched = sum(len(subjects) for subjects in unmatched_tracker.values())
        
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("=========================================\n")
            f.write("XIX CSV CONVERTER PROCESSING REPORT\n")
            f.write("System Developer: Zino\n")
            f.write("=========================================\n")
            f.write(f"  Date/Time: {timestamp}\n")
            f.write(f"  Target Selection: {target_string}\n")
            f.write(f"  Reference Strategy: {ref_strategy}\n")
            f.write("-----------------------------------------\n")
            
            f.write("STATISTICS:\n")
            f.write(f"  Total Files: {total_files} | Unmatched Subjects: {total_unmatched}\n")
            f.write(f"  Successful: {successful_files} | Failed: {failed_files}\n")
            f.write(f"  Total Unique Students Extracted: {total_unique_students}\n")
            f.write(f"  Total Subject Rows Extracted: {total_rows}\n\n\n")
            
            if metadata_warnings:
                f.write("⚠️ METADATA WARNINGS (Empty/Unknown Department or Course):\n")
                f.write("-" * 40 + "\n")
                for warn in metadata_warnings:
                    f.write(f"  {warn}\n")
                f.write("\n")
                
            f.write("FILE DETAILS:\n")
            f.write("----------------------------------------\n")
            for log in log_data: 
                f.write(f"  {log}\n")
            f.write("\n")
            
            f.write("=========================================\n")
            f.write("UNMATCHED SUBJECTS REPORT\n")
            f.write("=========================================\n")
            f.write(f"Total Unique Unmatched Subjects: {total_unmatched}\n")
            f.write("=========================================\n\n")
            
            if total_unmatched == 0:
                f.write("All subjects were successfully matched and normalized! 🎉\n")
            else:
                for course, subjects in sorted(unmatched_tracker.items()):
                    f.write(f"COURSE: {course}\n")
                    f.write("----------------------------------------\n")
                    for subject, files in sorted(subjects.items()):
                        files_str = ", ".join(sorted(files))
                        f.write(f"  ✗ {subject}\n")
                        f.write(f"    Seen in: {files_str}\n\n")

    def transform_excel_file(self, input_file_path, metadata, ref_dict, unmatched_tracker):
        try:
            if input_file_path.suffix.lower() == '.csv':
                sheets_dict = {'Sheet1': pd.read_csv(input_file_path, header=None)}
            else:
                sheets_dict = pd.read_excel(input_file_path, sheet_name=None, header=None)
        except Exception:
            return None
        
        transformed_data = []
        filename = os.path.basename(input_file_path)
        default_course = metadata.get('Course', '') or self._extract_course_from_ref_name(filename) or 'Unknown'
        
        self.normalizer.subject_mappings = ref_dict
        
        for sheet_name, df in sheets_dict.items():
            if df is None or df.empty:
                continue

            sheet_course = self._extract_course_from_ref_name(str(sheet_name))
            course = (
                default_course
                if default_course and default_course != 'Unknown'
                else (sheet_course if sheet_course and not sheet_course.upper().startswith('SHEET') else 'Unknown')
            )

            current_student_id, current_student_name, current_student_parsed = None, None, None
            i = 0
            while i < len(df):
                row = df.iloc[i]
                student_id, student_name = None, None
                
                if len(row) > 3 and not pd.isna(row[3]) and i > 0:  
                    cell_value = str(row[3]).strip()
                    if re.match(r'^[\d\-]+$', cell_value):
                        student_id = cell_value
                        if i > 0 and len(df.iloc[i-1]) > 3 and not pd.isna(df.iloc[i-1][3]):
                            student_name = str(df.iloc[i-1][3]).strip()
                            current_student_id = student_id
                            current_student_name = student_name
                            current_student_parsed = DataCleaner.parse_student_name(student_name)
                
                subject = row[9] if len(row) > 9 and not pd.isna(row[9]) else None
                
                if subject and current_student_id and current_student_name and current_student_parsed:
                    grade = row[12] if len(row) > 12 else None
                    units = row[14] if len(row) > 14 else None
                    
                    raw_subject_id = str(subject).strip()
                    if raw_subject_id and not re.match(r'^[A-Za-zÑñ\s]+$', raw_subject_id) is False:
                        
                        best_match, best_name, score = self.normalizer.find_best_match(raw_subject_id)
                        is_matched = score > 0.8
                        
                        norm_subject_id = best_match if is_matched else raw_subject_id
                        desc_title = best_name if is_matched else ''
                        
                        if not is_matched:
                            if course not in unmatched_tracker: unmatched_tracker[course] = {}
                            if raw_subject_id not in unmatched_tracker[course]: unmatched_tracker[course][raw_subject_id] = set()
                            unmatched_tracker[course][raw_subject_id].add(filename)
                        
                        new_row = {
                            'StudentID': current_student_id,
                            'Full Name': current_student_parsed['full_name'],
                            'First Name': current_student_parsed['first_name'],
                            'Middle Name': current_student_parsed['middle_name'],
                            'Last Name': current_student_parsed['last_name'],
                            'Extension Name': current_student_parsed['extension'],
                            'School Year': metadata.get('School Year', ''),
                            'Semester': metadata.get('Semester', ''),
                            'SubjectID': norm_subject_id,
                            'Descriptive Title': desc_title,
                            'Rating': DataCleaner.format_grade(grade),
                            'Credit': DataCleaner.format_units(units),
                            'Department': metadata.get('Department', ''),
                            'Course': course
                        }
                        transformed_data.append(new_row)
                i += 1
        
        if transformed_data:
            return pd.DataFrame(transformed_data)
        return None

    def process_directory(self, target_dir, selected_sy, username, explicit_ref_path=None):
        target_dir = Path(target_dir)
        files_to_process = [f for f in target_dir.rglob('*') if f.suffix.lower() in ['.csv', '.xls', '.xlsx', '.xlsm']]
        if not files_to_process: return None
        
        explicit_ref_dict = self.load_explicit_reference(explicit_ref_path)
        
        ref_cache = {}
        unmatched_tracker = {}
        processed_files, report_logs, metadata_warnings = [], [], []
        global_unique_students = set()
        
        total_files = len(files_to_process)
        successful_files = 0
        failed_files = 0
        total_records = 0
        collected_refs_used = set()
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            path_parts = target_dir.relative_to(self.paths.SCHOOL_YEARS_PATH).parts
            folder_prefix = "_".join(path_parts)
            folder_name = f"{folder_prefix}_{timestamp}"
        except ValueError:
            folder_name = f"LEGACY_{target_dir.name}_{timestamp}"

        output_dir = self.paths.PROCESSED_PATH / username / folder_name
        output_dir.mkdir(parents=True, exist_ok=True)
        
        for input_path in files_to_process:
            file_metadata = self.extract_metadata_from_path(input_path)
            course = file_metadata.get('Course', '')
            dept = file_metadata.get('Department', '')
            
            if not course or course == "Unknown" or not dept or dept == "Unknown":
                metadata_warnings.append(f"File: {input_path.name} | Dept: '{dept}' | Course: '{course}'")
            
            used_ref_name = "None"
            
            if explicit_ref_dict is not None and explicit_ref_path is not None:
                current_ref = explicit_ref_dict
                used_ref_name = explicit_ref_path.name
            else:
                if course not in ref_cache:
                    ref_cache[course] = self.auto_detect_reference(course, selected_sy)
                current_ref, used_ref_name = ref_cache[course]
            
            collected_refs_used.add(used_ref_name)
                
            transformed_df = self.transform_excel_file(input_path, file_metadata, current_ref, unmatched_tracker)  
            
            if transformed_df is not None and not transformed_df.empty:
                base_filename = input_path.stem
                output_csv = output_dir / f"{base_filename}_EXTRACTED.csv"
                transformed_df.to_csv(output_csv, index=False, encoding='utf-8-sig')
                
                processed_files.append(input_path.name)
                successful_files += 1
                extracted_rows = len(transformed_df)
                total_records += extracted_rows
                
                unique_ids = transformed_df['StudentID'].unique()
                global_unique_students.update(unique_ids)
                
                report_logs.append(f"SUCCESS: {input_path.name} -> {len(unique_ids)} students ({extracted_rows} rows). [Ref Used: {used_ref_name}]")
            else:
                failed_files += 1
                report_logs.append(f"FAILED/EMPTY: {input_path.name} -> No valid records found.")
                
        if successful_files > 0:
            try:
                target_string = " ".join(target_dir.relative_to(self.paths.SCHOOL_YEARS_PATH).parts).upper()
            except ValueError:
                target_string = selected_sy  
            
            if explicit_ref_path is not None:
                final_strategy = f"{explicit_ref_path.name} (Manual Override)"
            else:
                combined_refs = ", ".join(sorted(list(collected_refs_used)))
                final_strategy = f"{combined_refs} (Auto-Detect)"

            self.generate_processing_report(
                output_dir, report_logs, total_records, len(global_unique_students), 
                total_files, successful_files, failed_files, metadata_warnings, 
                target_string, final_strategy, unmatched_tracker
            )
            
        self.normalizer.save_learned_memory()
        
        # --- NEW: Return Dictionary with output path AND data stats for the Modal ---
        if successful_files > 0:
            return {
                "output_dir": output_dir,
                "unmatched_tracker": unmatched_tracker,
                "stats": {
                    "total_files": total_files,
                    "successful_files": successful_files,
                    "failed_files": failed_files,
                    "total_records": total_records,
                    "total_unique_students": len(global_unique_students)
                }
            }
        return None
