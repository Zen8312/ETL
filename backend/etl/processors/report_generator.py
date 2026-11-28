# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

"""Report generation utilities"""

from datetime import datetime
from pathlib import Path

class ReportGenerator:
    """Handles report generation"""
    
    def __init__(self):
        pass
    
    def generate_report(self, stats, reference_files, output_dir, unmatched_subjects=None):
        """Generate processing report"""
        report = []
        report.append("=" * 60)
        report.append("PROCESSING REPORT")
        report.append("System Developer: Zino")
        report.append("=" * 60)
        report.append(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"Subject Reference: {reference_files.get('subject', 'N/A')}")
        report.append(f"ID Reference: {reference_files.get('id', 'N/A')}")
        report.append("-" * 60)
        
        for key, value in stats.items():
            if key != 'unmatched_subjects':
                report.append(f"{key}: {value}")
        
        if unmatched_subjects:
            report.append("-" * 60)
            report.append("UNMATCHED SUBJECTS:")
            for subject in list(unmatched_subjects)[:20]:
                report.append(f"  • {subject}")
            if len(unmatched_subjects) > 20:
                report.append(f"  ... and {len(unmatched_subjects) - 20} more")
        
        report.append("=" * 60)
        
        # Save report
        report_file = output_dir / 'processing_report.txt'
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(report))
        
        return report
    
    def generate_history_report(self, processed_dirs):
        """Generate history report"""
        report = []
        report.append("=" * 60)
        report.append("PROCESSING HISTORY")
        report.append("=" * 60)
        
        for i, dir_path in enumerate(processed_dirs[:10], 1):
            mod_time = datetime.fromtimestamp(dir_path.stat().st_mtime)
            report_file = dir_path / 'processing_report.txt'
            
            if report_file.exists():
                with open(report_file, 'r') as f:
                    first_line = f.readline().strip()
            else:
                first_line = "No report found"
                
            report.append(f"{i}. {dir_path.name}")
            report.append(f"   Modified: {mod_time.strftime('%Y-%m-%d %H:%M')}")
            report.append(f"   {first_line}")
            report.append("")
        
        return report
