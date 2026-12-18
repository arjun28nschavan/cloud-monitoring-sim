terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.100.0"
    }
  }
}

provider "aws" {
  region = "ap-south-1"
}

variable "viewer_cidr" {
  type        = string
  description = "Single demo viewer IPv4 address with /32 prefix"
  validation {
    condition     = can(cidrnetmask(var.viewer_cidr)) && endswith(var.viewer_cidr, "/32")
    error_message = "Specify a single IPv4 /32."
  }
}

data "aws_vpc" "default" {
  default = true
}

data "aws_ssm_parameter" "linux" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_security_group" "demo" {
  name_prefix = "monitor-demo-"
  vpc_id      = data.aws_vpc.default.id
  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = [var.viewer_cidr]
  }
  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "demo" {
  ami                         = data.aws_ssm_parameter.linux.value
  instance_type               = "t3.small"
  associate_public_ip_address = true
  vpc_security_group_ids      = [aws_security_group.demo.id]
  user_data_replace_on_change = true
  metadata_options {
    http_tokens = "required"
  }
  root_block_device {
    volume_size           = 20
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }
  credit_specification {
    cpu_credits = "standard"
  }
  user_data = <<-BOOT
    #!/bin/bash
    set -eu
    dnf install -y docker git
    systemctl enable --now docker
    git clone https://github.com/arjun28nschavan/cloud-monitoring-sim.git /opt/sim
    cd /opt/sim
    git checkout --detach b73419d72ad0bd9e5300945140a38c25e86a896b
    docker build -t monitor:demo -f Dockerfile.vercel .
    docker run -d --restart unless-stopped -p 80:80 monitor:demo
  BOOT
  tags = { Name = "monitoring-demo" }
}
