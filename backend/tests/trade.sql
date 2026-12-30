-- Run as migration owner. All fixture writes are rolled back.
BEGIN;
DO $$
DECLARE
  buyer uuid := gen_random_uuid();
  seller uuid := gen_random_uuid();
  listing uuid := gen_random_uuid();
  request_id uuid := gen_random_uuid();
  bid uuid := gen_random_uuid();
  thread uuid := gen_random_uuid();
  purchase uuid := gen_random_uuid();
BEGIN
  INSERT INTO organizations VALUES (buyer,'Test buyer'),(seller,'Test seller');
  INSERT INTO memberships VALUES (gen_random_uuid(),buyer);
  INSERT INTO listings (id,organization_id,title,description,category,currency,unit,price,moq,status,created_at)
    VALUES (listing,seller,'Steel','','Metal','INR','kg',10,2,'active',now());
  INSERT INTO products (id,organization_id,listing_id,name,description,category,currency,unit,unit_price,moq,stock,status,is_listed_on_marketplace,created_at,updated_at)
    VALUES (gen_random_uuid(),seller,listing,'Steel','','Metal','INR','kg',10,2,40,'Active',true,now(),now());
  INSERT INTO rfqs (id,buyer_id,title,description,category,unit,currency,quantity_required,status,created_at)
    VALUES (request_id,buyer,'Steel','','Metal','kg','INR',10,'open',now());
  INSERT INTO rfq_bids (id,rfq_id,supplier_id,quantity_offered,price_per_unit,total_price,unit,currency,status,created_at)
    VALUES (bid,request_id,seller,10,10,100,'kg','INR','submitted',now());
  INSERT INTO negotiations (id,listing_id,buyer_id,seller_id,status,created_at)
    VALUES (thread,listing,buyer,seller,'open',now());
  INSERT INTO negotiation_bids (id,negotiation_id,sender_id,price,moq,created_at)
    VALUES (gen_random_uuid(),thread,buyer,10,2,now());
  INSERT INTO orders (id,order_number,title,buyer_id,seller_id,status,currency,total_amount,created_at,negotiation_id,rfq_bid_id)
    VALUES (purchase,purchase::text,'Steel',buyer,seller,'confirmed','INR',100,now(),thread,bid);
  INSERT INTO order_documents (id,order_id,storage_path,created_at) VALUES (gen_random_uuid(),purchase,'test',now());
  INSERT INTO order_status_history (id,order_id,status,created_at) VALUES (gen_random_uuid(),purchase,'confirmed',now());
  BEGIN
    INSERT INTO memberships VALUES (gen_random_uuid(),gen_random_uuid());
    RAISE EXCEPTION 'Orphan membership accepted';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  BEGIN
    UPDATE orders SET id = gen_random_uuid() WHERE id = purchase;
    RAISE EXCEPTION 'Order history reference broken';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  IF EXISTS (
    SELECT FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r'
    AND relname IN ('organizations','memberships','orders','products','listings','rfqs','rfq_bids',
                    'negotiations','negotiation_bids','order_documents','order_status_history','alembic_version')
    AND (NOT relrowsecurity OR has_table_privilege('anon',oid,'SELECT,INSERT,UPDATE,DELETE')
         OR has_table_privilege('authenticated',oid,'SELECT,INSERT,UPDATE,DELETE'))
  ) THEN RAISE EXCEPTION 'Direct client access detected'; END IF;
END $$;
ROLLBACK;
