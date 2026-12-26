-- Roda no banco restaurado, antes de ele entrar em uso. Vale para o Windows e para a VPS.
-- A copia e uma foto antiga: um pedido que nela ainda esperava pode ter sido cancelado, ou ja
-- publicado, depois dela. Nada sai sem uma nova autorizacao.
DO $$
DECLARE
  item record;
BEGIN
  IF to_regclass('public.publications') IS NULL THEN
    RETURN;  -- Copia anterior a Etapa 9F.
  END IF;

  UPDATE integration_settings SET publishing_enabled = false, scheduling_enabled = false;

  FOR item IN
    UPDATE publications SET
      status = CASE WHEN status = 'waiting' THEN 'canceled' ELSE 'uncertain' END,
      finished_at = CASE WHEN status = 'waiting' THEN now() END,
      next_check_at = CASE WHEN status <> 'waiting' AND remote_id IS NOT NULL THEN now() END,
      message = CASE WHEN status = 'waiting'
        THEN 'Cancelada porque uma cópia de segurança foi restaurada. Confira a rede antes de publicar.'
        ELSE 'Uma cópia de segurança foi restaurada durante este envio. Confira a rede e diga o que vê.'
      END
    WHERE status IN ('waiting', 'sending', 'processing', 'publishing')
    RETURNING id, status, message
  LOOP
    INSERT INTO publication_events (publication_id, status, message)
    VALUES (item.id, item.status, item.message);
  END LOOP;
END $$;
