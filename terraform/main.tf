terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

variable "environment" {
  type    = string
  default = "prod"
}

variable "db_password" {
  type      = string
  sensitive = true
}

resource "aws_db_instance" "expense_db" {
  identifier             = "ai-expense-tracker-${var.environment}"
  engine                 = "postgres"
  engine_version         = "15.4"
  instance_class         = "db.t3.micro"
  allocated_storage      = 20
  storage_encrypted      = true
  db_name                = "expenses"
  username               = "expense_admin"
  password               = var.db_password
  skip_final_snapshot    = true
  publicly_accessible    = false
}

resource "aws_secretsmanager_secret" "app_secrets" {
  name        = "ai-expense-tracker/${var.environment}/credentials"
  description = "GROQ_API_KEY and DATABASE_URL for AI Expense Tracker"
}

resource "aws_cloudwatch_log_group" "siem_audit_logs" {
  name              = "/aws/ai-expense-tracker/${var.environment}/siem-audit"
  retention_in_days = 90
}

resource "aws_cloudtrail" "siem_trail" {
  name                          = "ai-expense-tracker-${var.environment}-trail"
  s3_bucket_name                = "ai-expense-tracker-audit-logs-${var.environment}"
  include_global_service_events = true
  is_multi_region_trail         = true
  enable_log_file_validation    = true
}
