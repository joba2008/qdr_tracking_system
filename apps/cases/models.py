from django.db import models


class SourceFile(models.Model):
    STATUS_CHOICES = [
        ('NEW', 'New'),
        ('SUCCESS', 'Success'),
        ('FAILED', 'Failed'),
        ('PARTIAL', 'Partial'),
    ]

    file_name = models.CharField(max_length=255)
    file_path = models.CharField(max_length=1000)
    file_hash = models.CharField(max_length=64, unique=True)
    import_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='NEW')
    total_rows = models.IntegerField(default=0)
    success_rows = models.IntegerField(default=0)
    failed_rows = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default='')
    imported_at = models.DateTimeField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'qdr_source_file'

    def __str__(self):
        return f"{self.file_name} ({self.import_status})"


class RawQdrRecord(models.Model):
    CODE_CHOICES = [
        ('QDR', 'QDR'),
        ('CQDR', 'CQDR'),
    ]

    source_file = models.ForeignKey(SourceFile, on_delete=models.CASCADE, related_name='records')
    row_no = models.IntegerField()
    design_id = models.CharField(max_length=50, blank=True, null=True)
    device = models.CharField(max_length=100, blank=True, null=True)
    lot_id = models.CharField(max_length=100, blank=True, null=True)
    npi = models.CharField(max_length=20, blank=True, null=True)
    automotive = models.CharField(max_length=20, blank=True, null=True)
    package_type = models.CharField(max_length=50, blank=True, null=True)
    die_in_complete = models.CharField(max_length=50, blank=True, null=True)
    product_family = models.CharField(max_length=100, blank=True, null=True)
    code_raw = models.CharField(max_length=100, blank=True, null=True)
    code_normalized = models.CharField(max_length=10, choices=CODE_CHOICES, blank=True, null=True)
    mes_scrap_location = models.CharField(max_length=100, blank=True, null=True)
    mes_scrap_code = models.CharField(max_length=100, blank=True, null=True)
    scrap_code_mode = models.CharField(max_length=100, blank=True, null=True)
    scrap_qty = models.DecimalField(max_digits=18, decimal_places=4, blank=True, null=True)
    input_qty = models.DecimalField(max_digits=18, decimal_places=4, blank=True, null=True)
    pass_qty = models.DecimalField(max_digits=18, decimal_places=4, blank=True, null=True)
    result_text = models.TextField(blank=True, null=True)
    scrap_datetime = models.DateTimeField(blank=True, null=True)
    true_trigger_text = models.CharField(max_length=500, blank=True, null=True)
    true_trigger_flag = models.BooleanField(default=False)
    type_s = models.CharField(max_length=100, blank=True, null=True)
    defect_mode = models.CharField(max_length=200, blank=True, null=True)
    station = models.CharField(max_length=100, blank=True, null=True)
    is_valid = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'qdr_raw_record'
        unique_together = [('source_file', 'row_no')]
        indexes = [
            models.Index(fields=['lot_id'], name='ix_qdr_raw_record_lot_id'),
            models.Index(fields=['scrap_datetime'], name='ix_qdr_raw_record_scrap_dt'),
        ]

    def __str__(self):
        return f"Row {self.row_no} - {self.lot_id} ({self.code_normalized})"


class QdrCase(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETE', 'Complete'),
    ]

    case_no = models.CharField(max_length=50, unique=True)
    business_key = models.CharField(max_length=500, unique=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    design_id = models.CharField(max_length=50, blank=True, null=True)
    device = models.CharField(max_length=100, blank=True, null=True)
    lot_id = models.CharField(max_length=100, blank=True, null=True)
    npi = models.CharField(max_length=20, blank=True, null=True)
    automotive = models.CharField(max_length=20, blank=True, null=True)
    qdr_flag = models.BooleanField(default=False)
    cqdr_flag = models.BooleanField(default=False)
    mes_scrap_location = models.CharField(max_length=100, blank=True, null=True)
    mes_scrap_code = models.CharField(max_length=100, blank=True, null=True)
    type_s = models.CharField(max_length=100, blank=True, null=True)
    defect_mode = models.CharField(max_length=200, blank=True, null=True)
    station = models.CharField(max_length=100, blank=True, null=True)
    scrap_qty = models.DecimalField(max_digits=18, decimal_places=4, blank=True, null=True)
    input_qty = models.DecimalField(max_digits=18, decimal_places=4, blank=True, null=True)
    pass_qty = models.DecimalField(max_digits=18, decimal_places=4, blank=True, null=True)
    result_text = models.TextField(blank=True, null=True)
    scrap_datetime = models.DateTimeField(blank=True, null=True)
    true_trigger_text = models.CharField(max_length=500, blank=True, null=True)
    true_trigger_flag = models.BooleanField(default=False)
    owner_name = models.CharField(max_length=100, blank=True, null=True)
    assigned_by = models.CharField(max_length=100, blank=True, null=True)
    assigned_at = models.DateTimeField(blank=True, null=True)
    create_ticket_time = models.DateTimeField(blank=True, null=True)
    affected_qty = models.DecimalField(max_digits=18, decimal_places=4, blank=True, null=True)
    latest_action = models.TextField(blank=True, null=True)
    root_cause = models.TextField(blank=True, null=True)
    containment_action = models.TextField(blank=True, null=True)
    corrective_action = models.TextField(blank=True, null=True)
    remark = models.TextField(blank=True, null=True)
    completed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'qdr_case'
        indexes = [
            models.Index(fields=['status'], name='ix_qdr_case_status'),
            models.Index(fields=['owner_name'], name='ix_qdr_case_owner_name'),
            models.Index(fields=['lot_id'], name='ix_qdr_case_lot_id'),
        ]

    def __str__(self):
        return f"{self.case_no} - {self.lot_id} ({self.status})"


class CaseActionLog(models.Model):
    case = models.ForeignKey(QdrCase, on_delete=models.CASCADE, related_name='action_logs')
    action_type = models.CharField(max_length=30)
    old_status = models.CharField(max_length=20, blank=True, null=True)
    new_status = models.CharField(max_length=20, blank=True, null=True)
    action_detail = models.TextField(blank=True, null=True)
    operator_name = models.CharField(max_length=100, blank=True, null=True)
    operated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'qdr_case_action_log'
        ordering = ['-operated_at']

    def __str__(self):
        return f"{self.case.case_no} - {self.action_type} at {self.operated_at}"
