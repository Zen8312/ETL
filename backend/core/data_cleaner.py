# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import re
import pandas as pd

class DataCleaner:
    """Handles deep string cleaning, grade formatting, and name parsing."""
    
    @staticmethod
    def parse_student_name(name_string):
        """Parse student name from format 'LastName Suffix, FirstName MiddleName'"""
        if pd.isna(name_string) or name_string == "":
            return {'full_name': '', 'first_name': '', 'middle_name': '', 'last_name': '', 'extension': ''}
        
        name = str(name_string).strip()
        extension, last_name, first_name, middle_name = '', '', '', ''
        
        if ',' in name:
            last_part, first_part = name.split(',', 1)
            last_part, first_part = last_part.strip(), first_part.strip()
            
            extension_patterns = r'\s+(Jr\.?|Sr\.?|III|IV|V|II|I{2,})$'
            extension_match = re.search(extension_patterns, last_part, re.IGNORECASE)
            
            if extension_match:
                extension = extension_match.group(1).strip()
                last_name = re.sub(extension_patterns, '', last_part, flags=re.IGNORECASE).strip()
            else:
                last_name = last_part
            
            name_parts = first_part.split()
            if len(name_parts) >= 1:
                first_name = name_parts[0]
                if len(name_parts) > 1:
                    middle_candidate = ' '.join(name_parts[1:])
                    if len(middle_candidate) == 1 or (len(middle_candidate) == 2 and middle_candidate.endswith('.')):
                        middle_name = middle_candidate
                    else:
                        sub_parts = middle_candidate.split()
                        if len(sub_parts) > 1:
                            if len(sub_parts[-1]) == 1 or (len(sub_parts[-1]) == 2 and sub_parts[-1].endswith('.')):
                                middle_name = sub_parts[-1]
                                first_name = first_name + ' ' + ' '.join(sub_parts[:-1])
                            else:
                                first_name = first_name + ' ' + middle_candidate
                        else:
                            if len(middle_candidate) == 1 or (len(middle_candidate) == 2 and middle_candidate.endswith('.')):
                                middle_name = middle_candidate
                            else:
                                first_name = first_name + ' ' + middle_candidate
        else:
            last_name = name
        
        full_name = ' '.join([p for p in [first_name, middle_name, last_name, extension] if p])
        return {
            'full_name': full_name, 'first_name': first_name, 
            'middle_name': middle_name, 'last_name': last_name, 'extension': extension
        }

    @staticmethod
    def format_grade(grade):
        if pd.isna(grade) or grade == '': return ''
        grade_str = str(grade).strip().upper()
        if grade_str in ['DR', 'DR.', 'DRP', 'DROP', 'DR/D']: return 'DR'
        elif grade_str in ['INC', 'INCOMPLETE']: return 'INC'
        elif grade_str in ['S', 'SAT', 'SATISFACTORY']: return 'S'
        elif grade_str in ['U', 'UNSAT', 'UNSATISFACTORY']: return 'U'
        try:
            return f"{float(grade_str):.1f}"
        except ValueError:
            return grade_str

    @staticmethod
    def format_units(units):
        if pd.isna(units) or units == '': return ''
        try:
            return f"{float(units):.2f}"
        except ValueError:
            return str(units)
