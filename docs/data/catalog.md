# Populate a fresh application catalog

[Project home](../../README.md) · [Database schema](schema.md) · [Backup and restore](../operations/docker.md)

The [collector](collection.md) and the Compose application use separate databases by default. A successful health check confirms the API responds. It says nothing about product availability.

## Choose the transfer scope

For a public demo, transfer only the catalog tables. Keep user accounts, chat history, notes, credentials and scraper checkpoints out of the export. Use the full restore procedure in the operations guide only when recovering a trusted application backup.

## Import from a compatible PostgreSQL catalog

Run the following from the repository root with the stack running. Replace `source-container` and `source_database` with the source PostgreSQL container and database names. The example assumes the source container allows its local postgres role to read the tables. Use matching schema versions and data you have permission to distribute.

Confirm the target is the default `afofa` database and all three counts are zero. For a populated destination, back it up and use a separate empty database instead.

```sh
docker compose exec -T db psql -U afofa -d afofa -c "SELECT (SELECT count(*) FROM categories) AS categories, (SELECT count(*) FROM products) AS products, (SELECT count(*) FROM product_categories) AS memberships;"
```

Pause writes during the transfer. The custom-format archive avoids binary redirection through PowerShell. Choose an unused filename and keep the archive private.

```sh
docker exec source-container pg_dump -U postgres -d source_database -Fc --data-only -t public.categories -t public.products -t public.product_categories -f /tmp/catalog.dump
docker cp source-container:/tmp/catalog.dump ./catalog.dump
docker compose cp ./catalog.dump db:/tmp/catalog.dump
docker compose exec -T db pg_restore -U afofa -d afofa --data-only --no-owner --no-acl --exit-on-error --single-transaction /tmp/catalog.dump
docker compose exec -T db psql -U afofa -d afofa -c "SELECT setval(pg_get_serial_sequence('categories','category_id'), COALESCE(MAX(category_id),1), COUNT(*) > 0) FROM categories;"
```

Stop on any error. Compare the counts with the source, then remove the temporary archive copies when no longer needed. This transfer leaves the source unchanged.

## Build and verify feature vectors

This example omits embeddings so the destination can generate them with its configured model. Allow network access for the first model download.

```sh
docker compose exec backend python manage.py enqueue_feature_embeddings
docker compose logs --tail 30 worker
docker compose exec -T db psql -U afofa -d afofa -c "SELECT embedding_model, count(DISTINCT product_id) AS products, count(*) AS vectors FROM product_feature_embeddings GROUP BY embedding_model;"
```

The default command queues products without vectors for the active model. Products without usable feature descriptions may have no vectors. Several vectors can belong to one product. Verify the graph with a category that has members.

```sh
docker compose exec -T db psql -U afofa -d afofa -c "SELECT c.name, count(*) AS products FROM categories c JOIN product_categories pc USING(category_id) WHERE c.is_active GROUP BY c.category_id ORDER BY products DESC LIMIT 5;"
```

## Preserve compatible embeddings during transfer

For a source that already has vectors from the same model, include `-t public.product_feature_embeddings` in the **original** dump command. Verify the destination vector table is empty before restoring. Use the same four-table transfer scope as the Railway demo. Reset both identity sequences after importing and compare vector counts by model using the query above.

```sh
docker compose exec -T db psql -U afofa -d afofa -c "SELECT setval(pg_get_serial_sequence('product_feature_embeddings','id'), COALESCE(MAX(id),1), COUNT(*) > 0) FROM product_feature_embeddings;"
```

A different model can produce incompatible vectors even when it returns the same number of dimensions. For a model change, use the three-table import and generate new embeddings.
