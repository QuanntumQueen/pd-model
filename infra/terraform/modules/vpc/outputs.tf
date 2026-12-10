output "network_id" {
  value = yandex_vpc_network.this.id
}

output "subnet_ids" {
  description = "ID подсетей по зонам"
  value       = { for zone, s in yandex_vpc_subnet.this : zone => s.id }
}

output "subnet_cidrs" {
  value = [for s in yandex_vpc_subnet.this : s.v4_cidr_blocks[0]]
}
