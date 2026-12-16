# Get Started with OptiSigns API

Article URL: https://support.optisigns.com/hc/en-us/articles/4414563863827-Get-Started-with-OptiSigns-API

The easiest way to get started with the development is to use the provided web-based GraphQL IDE.  You can access it from here.
<https://graphql-gateway.optisigns.com/graphql>

You also will need API key to provide authorization to your account. You can learn how to get your API key from [here](4414563797139-generate-manage-an-optisigns-api-key.md).

#### **Query and Mutation**

GraphQL provides two ways than you can interact with your data. Query is used to read or fetch data from the server. Mutation is used to modify or post data to the server.

#### **Fetch the devices**

This query will list all the devices available in your account. You can specify what fields you are interested and get it returned from the result.

```json
query{  devices (query : {}) {    page{      edges{        cursor,        node{          _id,          deviceName,          UUID,          pairingCode,          currentType,          currentAssetId,          currentPlaylistId,          localAppVersion,        }      }    }  }}
```

![image](https://support.optisigns.com/hc/article_attachments/36565329200147)

#### **Fetch a specific asset**

If you want to fetch the data following a condition, you can do so by supply an argument. This query will get the asset named "Houston Weather Test" in your account.

```json
query{  assets (query : {originalFileName:"Houston Weather Test"}) {    page{      edges{        cursor,        node{          _id,          appType,          fileType,          name,          filename        }      }    }  }}
```

![image](https://support.optisigns.com/hc/article_attachments/36565329203091)

**Previous Article - [Generate and Manage API Key](4414563797139-generate-manage-an-optisigns-api-key.md)**

**Next Article - [GraphQL API Tutorial: Pair and Assign Content to Screen](4414553099667-graphql-api-tutorial-pair-and-assign-content-to-screen.md)**

---

## Related Articles

- [GraphQL API Tutorial: Pair and Assign Content to Screen](4414553099667-graphql-api-tutorial-pair-and-assign-content-to-screen.md)
- [Generate & Manage an OptiSigns API Key](4414563797139-generate-manage-an-optisigns-api-key.md)
- [API Reference](4414558392339-api-reference.md)
- [Tutorial: Create, Update, Add, Remove items from Playlists](4414558295955-tutorial-create-update-add-remove-items-from-playlists.md)
- [How to Integrate API and Publish API Data via OptiSync](22875592994195-how-to-integrate-api-and-publish-api-data-via-optisync.md)

---
Article URL: https://support.optisigns.com/hc/en-us/articles/4414563863827-Get-Started-with-OptiSigns-API
