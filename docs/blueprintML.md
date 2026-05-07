Blueprint Churn ML
                                                                                      
  Делал бы это в 8 шагах.                                                             
                                                                                      
  1. Зафиксировать постановку                                                         
  Цель: предсказать отток в ближайшие 30 дней.                                        
                                                                                      
  Рабочее определение churn=1 на дату as_of_date:                                     
                                                                                      
  - в следующие 30 дней у клиента нет новых посещений;                                
  - нет нового платежа или нового/продленного абонемента;                             
  - текущая активность фактически обнулилась.                                         
                                                                                      
  Это правило нужно оформить в одном месте, например:                                 
                                                                                      
  - ml/churn/targets.py                                                               
                                                                                      
  Ключевая функция:                                                                   
                                                                                      
  - build_churn_target(client_id, as_of_date, horizon_days=30) -> int                 
                                                                                      
  2. Слой признаков                                                                   
  Нужен отдельный feature builder, не внутри views.                                   
                                                                                      
  Файлы:                                                                              
                                                                                      
  - ml/churn/features.py                                                              
  - ml/churn/schema.py                                                                
                                                                                      
  Функции:                                                                            
                                                                                      
  - build_client_features(client, as_of_date) -> dict                                 
  - build_feature_frame(as_of_dates: list[date]) -> pd.DataFrame                      
                                                                                      
  Минимальный набор признаков:                                                        
                                                                                      
  - days_since_joined                                                                 
  - days_since_last_attendance                                                        
  - attendances_7d, attendances_30d, attendances_90d                                  
  - attendance_trend_30_vs_prev_30                                                    
  - bookings_30d                                                                      
  - cancel_rate_90d                                                                   
  - no_show_rate_90d                                                                  
  - payments_90d_count                                                                
  - payments_90d_sum                                                                  
  - days_since_last_payment                                                           
  - memberships_total                                                                 
  - days_to_membership_end                                                            
  - membership_auto_renew                                                             
  - active_freeze_now                                                                 
  - interactions_30d                                                                  
  - retention_interactions_30d                                                        
  - branch                                                                            
  - client_status                                                                     
                                                                                      
  Важно:                                                                              
                                                                                      
  - только данные, известные на as_of_date;                                           
  - никакой утечки из будущего.                                                       
                                                                                      
  3. Исторический dataset                                                             
  Нужны не “клиенты сейчас”, а исторические срезы.                                    
                                                                                      
  Файлы:                                                                              
                                                                                      
  - ml/churn/dataset.py                                                               
                                                                                      
  Функции:                                                                            
                                                                                      
  - generate_observation_dates(start, end, step_days=7)                               
  - build_training_dataset()                                                          
                                                                                      
  Логика:                                                                             
                                                                                      
  - берем каждого клиента;                                                            
  - строим много as_of_date по истории;                                               
  - на каждую дату считаем признаки;                                                  
  - на следующие 30 дней считаем target.                                              
                                                                                      
  Выход:                                                                              
                                                                                      
  - таблица вида:                                                                     
      - client_id                                                                     
      - as_of_date                                                                    
      - feature_*                                                                     
      - target_churn_30d                                                              
                                                                                      
  4. Генерация достаточных данных                                                     
  Текущего seed_demo для ML мало. Нужна отдельная генерация именно исторических       
  событий.                                                                            
                                                                                      
  Делал бы новую команду:                                                             
                                                                                      
  - python manage.py seed_ml_history --clients 3000 --months 18                       
                                                                                      
  Файл:                                                                               
                                                                                      
  - crm/management/commands/seed_ml_history.py                                        
                                                                                      
  Что она должна генерировать:                                                        
                                                                                      
  - 3000-10000 клиентов;                                                              
  - историю на 12-24 месяца;                                                          
  - реалистичные Membership, Payment, Booking, Attendance, Interaction;               
  - разные паттерны:                                                                  
      - лояльный;                                                                     
      - затухающий;                                                                   
      - хаотичный;                                                                    
      - premium;
      - trial-drop;                                                                   
      - reactivated.                                                                  
                                                                                      
  Это важнее, чем просто “больше строк”.                                              

  Правило генерации:                                                                  
                                                                                      
  - сначала назначаем клиенту поведенческий профиль;                                  
  - потом генерируем события в соответствии с ним;                                    
  - потом часть клиентов специально переводим в churn-like поведение.                 
                                                                                      
  Минимум для первой полезной модели:                                                 
                                                                                      
  - 3000+ клиентов                                                                    
  - 50000+ посещений                                                                  
  - 20000+ бронирований                                                               
  - 10000+ платежей                                                                   
  - 10000+ interaction events                                                         
  - хотя бы 1000+ положительных churn-сэмплов                                         
                                                                                      
  Иначе модель будет игрушечной.
                                                                                      
  7. Интеграция в UI                                                                  
  Куда вывести:                                                                       
                                                                                      
  - /abs/path/C:/Users/Asus/PycharmProjects/NeonPulseCRM/templates/pages/             
    client_profile.html                                                               
      - risk score                                                                    
      - risk band                                                                     
      - top factors                                                                   
  - /abs/path/C:/Users/Asus/PycharmProjects/NeonPulseCRM/templates/pages/             
    manager_kpis.html                                                                 
      - топ клиентов с высоким риском                                                 
  - staff CRM                                                                         
      - фильтр “высокий риск оттока”                                                  
                                                                                      
  В /abs/path/C:/Users/Asus/PycharmProjects/NeonPulseCRM/ui/views.py уже есть выборка 
  ml_results, это упростит встраивание.                                               
                                                                                      
  8. Тесты                                                                            
  Добавить:                                                                           
                                                                                      
  - unit:                                                                             
      - корректность feature builder;                                                 
      - корректность target builder;                                                  
      - отсутствие утечки по датам;                                                   
  - integration:                                                                      
      - seed_ml_history создает достаточно данных;                                    
      - train_churn_model создает артефакт и MLModel;                                 
      - score_churn создает MLResult.                                                 
                                                                                      
  Файлы:                                                                              
                                                                                      
  - crm/tests_ml.py или расширить /abs/path/C:/Users/Asus/PycharmProjects/            
    NeonPulseCRM/crm/tests.py                                                         
                                                                                      
  Новая структура                                                                     
  Я бы добавил так:                                                                   
                                                                                      
  ml/                                                                                 
    churn/                                                                            
      __init__.py                                                                     
      features.py                                                                     
      targets.py                                                                      
      dataset.py                                                                      
      train.py                                                                        
      score.py                                                                        
      persistence.py                                                                  
      schema.py                                                                       
  artifacts/                                                                          
                                                                                      
  Новые команды                                                                       
                                                                                      
  - seed_ml_history                                                                   
  - train_churn_model                                                                 
  - score_churn                                                                       
                                                                                      
  Порядок реализации                                                                  
                                                                                      
  1. seed_ml_history                                                                  
  2. targets.py                                                                       
  3. features.py                                                                      
  4. dataset.py                                                                       
  5. train_churn_model                                                                
  6. score_churn                                                                      
  7. UI                                                                               
  8. tests                                                                            
                                                                                      
  Что важно не сломать                                                                
                                                                                      
  - не использовать status как главный таргет без проверки поведения;                 
  - не строить dataset из “текущего состояния”;                                       
  - не смешивать demo seed и ML seed в одну команду;                                  
  - не генерировать случайный churn без поведенческой логики.                         
                                                                                      
  Практический MVP                                                                    
  Если делать быстро, но правильно:                                                   
                                                                                      
  - 3000 клиентов                                                                     
  - 18 месяцев истории                                                                
  - weekly snapshots                                                                  
  - LogisticRegression                                                                
  - score в MLResult                                                                  
  - вывод риска в профиле клиента и у менеджера                                       
                                                                                      
  Если хотите, следующим сообщением я могу дать уже совсем прикладной план:           
                                                                                      
  - какие именно поля и функции писать в каждом файле                                 
  - формат synthetic data generator                                                   
  - пример target logic                                                               
  - пример feature table для churn.