# These passwords are never written to Terraform's state or plan files. They exist only while it runs.
# If an apply stops halfway, the database and its secret can disagree. Raise password_version to set both again.
ephemeral "random_password" "new" {
  for_each = toset(["admin", "dms"])

  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "admin" {
  name_prefix             = "${var.project}-postgres-admin-"
  description             = "Owner of the shop database"
  recovery_window_in_days = 0 # gone at once on destroy, so it stops costing
}

resource "aws_secretsmanager_secret_version" "admin" {
  secret_id                = aws_secretsmanager_secret.admin.id
  secret_string_wo         = ephemeral.random_password.new["admin"].result
  secret_string_wo_version = var.password_version
}

resource "aws_db_subnet_group" "main" {
  name       = var.project
  subnet_ids = aws_subnet.public[*].id
}

resource "aws_db_parameter_group" "cdc" {
  name_prefix = "${var.project}-cdc-"
  family      = "postgres17"

  parameter {
    name         = "rds.logical_replication"
    value        = "1"
    apply_method = "pending-reboot"
  }

  # A stopped DMS task leaves its slot behind, and Postgres then keeps the log forever. Past 4 GB it gives up on
  # the slot instead of filling the disk. The price is a new full load.
  parameter {
    name  = "max_slot_wal_keep_size"
    value = "4096" # MB
  }

  # Give a slow DMS five minutes, less a second, before Postgres hangs up. DMS asks for less than five.
  parameter {
    name  = "wal_sender_timeout"
    value = "299000" # ms
  }

  parameter {
    name         = "rds.force_ssl"
    value        = "1"
    apply_method = "pending-reboot" # already the default in Postgres 17, and AWS reports it this way
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_db_instance" "shop" {
  identifier     = "${var.project}-postgres"
  engine         = "postgres"
  engine_version = "17.12"
  instance_class = "db.t4g.micro"

  allocated_storage = 20 # the smallest gp3 disk. No autoscaling, because a full disk here is a fault to look at
  storage_type      = "gp3"
  storage_encrypted = true

  db_name             = "shop"
  username            = "shop_admin"
  password_wo         = ephemeral.random_password.new["admin"].result
  password_wo_version = var.password_version

  parameter_group_name   = aws_db_parameter_group.cdc.name
  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.database.id]
  publicly_accessible    = true # reachable only from my_ip, see network.tf

  # The generator can rebuild every row, so there is nothing to back up or keep
  multi_az                   = false
  backup_retention_period    = 0
  skip_final_snapshot        = true
  deletion_protection        = false
  auto_minor_version_upgrade = false
  apply_immediately          = true

  depends_on = [aws_internet_gateway.main]
}

# DMS signs in as its own user, which can only read the shop. A script creates that user after the database is up.
resource "aws_secretsmanager_secret" "dms" {
  name_prefix             = "${var.project}-postgres-dms-"
  description             = "Read-only user for DMS"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "dms" {
  secret_id                = aws_secretsmanager_secret.dms.id
  secret_string_wo_version = var.password_version

  secret_string_wo = jsonencode({
    username = "dms_reader"
    password = ephemeral.random_password.new["dms"].result
    host     = aws_db_instance.shop.address
    port     = aws_db_instance.shop.port
  })
}
