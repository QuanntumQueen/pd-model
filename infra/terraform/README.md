# Terraform: инфраструктура в Yandex Cloud

Облачная часть проекта: сеть, кластер Kubernetes, бакеты, реестр образов и логи.

В облаке конфигурация не запускалась. Код проверен через
`terraform validate`, лог лежит в `reports/terraform/validate.log`. Повторить проверку:

```
bash scripts/tf_check.sh
```

## Что и где находится

```
bootstrap/                бакет для state
environments/staging/     тестовое окружение
environments/production/  рабочее окружение
modules/vpc/              сеть и подсети в трёх зонах, NAT
modules/kubernetes/       кластер, узлы CPU и GPU, security groups
modules/storage/          бакеты dvc, mlflow, drift и Container Registry
modules/monitoring/       Cloud Logging и дашборд
```

Окружения собирают модули вместе. Staging и production отличаются только параметрами:
в staging узлы меньше (4 ГБ вместо 8), их не больше двух в зоне, ВМ прерываемые (дешевле,
но облако может их остановить), GPU выключен.

## Кластер

Мастер региональный, по одной реплике в зонах a, b и d (зону c Яндекс закрыл
для новых ресурсов). Узлы CPU разбиты на группы по зонам, каждая масштабируется сама
от 1 до 3 узлов. Группа GPU (T4) масштабируется от нуля, то есть без нагрузки не стоит денег.
Для текущей модели GPU не нужен: в бенчмарке этапа 1 ONNX на CPU оказался быстрее.

Версия Kubernetes 1.33.

## Безопасность

Security groups закрывают сеть снаружи. API кластера открыт только адресам из `admin_cidrs`,
у этой переменной нет значения по умолчанию. Узлы без публичных IP, в интернет выходят через NAT.
Внутри кластера включён Calico, правила NetworkPolicy будут вместе с манифестами (этап 3).

Секреты кластера и бакеты шифруются ключами KMS. У сервисных аккаунтов минимальные роли:
например, узлы могут только скачивать образы из реестра.

## State

State лежит в бакете Object Storage. Бакет создаёт `bootstrap`, у него самого state локальный.
От одновременного запуска двух `apply` защищает `use_lockfile`.

## Как развернуть

Нужен аккаунт Yandex Cloud и токен в `YC_TOKEN`.

```
cd bootstrap
terraform init && terraform apply -var cloud_id=... -var folder_id=...
export AWS_ACCESS_KEY_ID=$(terraform output -raw access_key)
export AWS_SECRET_ACCESS_KEY=$(terraform output -raw secret_key)

cd ../environments/staging
cp terraform.tfvars.example terraform.tfvars
terraform init && terraform apply
```

Production так же, из `environments/production`.
